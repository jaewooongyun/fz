---
name: fz-plan
description: >-
  계획 수립 + 영향 범위 분석 + 설계. 요구사항 분해와 코드베이스 영향 탐색.
  예: 계획 세워줘, 설계해줘, 아키텍처 잡아줘, 요구사항 분석 (비사용: 접근 불명확 시 →fz-discover, 구현 →fz-code)
user-invocable: true
argument-hint: "[기능/요구사항 설명]"
allowed-tools: >-
  mcp__plugin_fz_serena__find_symbol,
  mcp__plugin_fz_serena__get_symbols_overview,
  mcp__plugin_fz_serena__find_referencing_symbols,
  mcp__plugin_fz_serena__find_implementations,
  mcp__plugin_fz_serena__activate_project,
  mcp__context7__resolve-library-id, mcp__plugin_context7_context7__resolve-library-id,
  mcp__context7__query-docs, mcp__plugin_context7_context7__query-docs,
  Bash(grep *), Bash(*/scripts/gpt-call.sh*), Bash(*/scripts/gpt_independent.sh*), Bash(*/scripts/gpt-exec.sh*), Bash(*/scripts/gpt-choice.sh*), Bash(python3 */scripts/*), Read, Grep, Glob
metadata:
  provides: [planning, architecture-analysis]
  needs: [none]
  intent-triggers:
    - "계획|설계|아키텍처|요구사항"
    - "plan|design|architect|requirement"
    - "리팩토링|치환|흡수|migration|refactor"
---

# /fz-plan - 계획 + 설계 스킬

> **행동 원칙**: 요구사항을 구조적으로 분해하고, 코드베이스 영향 분석을 통해 정확한 구현 계획을 수립한다.

## 개요

> ⛔ Phase 0 (작업 폴더) → 0b (맥락) → 0c (제약 실측) → 0.5 (방향) → 1 (계획) → 1.5 (Swift 점검) → 1b (독립 플랜 대조) → 2 (다른 눈) → 3 (반영 · 승인) → 마감 → /fz-code

- **Lead 가 계획을 처음부터 끝까지 세운다.** 크기에 따라 방식을 바꾸지 않는다. 다 세우면 만들지 않은 쪽이 한 번 본다(정본 `modules/mode-gate.md`)
- 이 문서의 절 순서가 실행 순서다. compact 뒤 절차가 보이지 않으면 이 SKILL.md 를 다시 Read 한다
- 계획 문서는 `{WORK_DIR}/plan/plan-final.md` 하나다. 첫 줄 아래 `상태: 초안` 으로 시작해 고쳐 쓰고, 승인되면 `상태: 승인 {날짜}` 로 바꾼다. 판마다 새 파일을 만들지 않는다
- 전수 · 개수 · 부정 주장("0건" · "~뿐")을 적으면 `modules/cross-validation.md` § Coverage Gate 를, 부정 주장에는 § Negative-Result Gate 도 적용한다. 앞의 것은 범위를, 뒤의 것은 도구가 찾을 수 있었는지를 본다

```bash
/fz-plan "새 기능 계획해줘"        /fz-plan "피드백 반영해서 수정해줘"
/fz-plan "아키텍처를 더 상세하게"   /fz-plan "Gate 2 통과 확인해줘"
```

## 모듈 참조

| 모듈 | 용도 |
|------|------|
| modules/rtm.md | Requirements Traceability Matrix — plan이 생성, code가 갱신, review가 검증 |
| modules/code-transform-validation.md | 코드 변환 동등성 — Transformation Spec + 검증 체크리스트 (패턴 변환 시) |
| modules/uncertainty-verification.md | 기술적 주장 → Default-Deny 검증 (하네스 원칙, Transformation Spec Pilot) |
| modules/promotion-ledger.md | P1/P2 조치 eligible session 관측 기록 (학습 승격 금지) |

## 스택 스킬 (있으면 쓴다 · 없어도 진행)
> 상태 줄의 `스택 스킬` 에 이름이 있거나 Swift 파일을 다루는 경우에만 `modules/stack-skill.md` 를 따른다(부르기 · 읽을 참조 · `## 스택 스킬 판정` 칸). 보는 쪽에는 Skill 도구가 없으므로 그 스킬이 요구하는 것 몇 줄을 `스택 스킬 요구 사항` 으로 브리프에 싣는다.

---

## ⛔ Phase 0: Work Dir Pre-flight
> 참조: `modules/context-artifacts.md` → "Work Dir Resolution" 섹션. **Phase 0b 전에 반드시 실행.**

1. 인자에서 `[A-Z]{2,6}-\d{2,5}` 패턴 추출
2. 패턴 있으면 → `{CWD}/{TICKET}/` 폴더 + index.md 생성 (없으면) + WORK_DIR 설정
3. 패턴 없으면 → 브랜치명 확인 → 없으면 기본 저장 — 날짜 폴더 `{CWD}/NOTASK-{YYYYMMDD}/` 를 선점하고 한 줄로 알린다(같은 날 겹침 · 저장하지 말라는 답 · 쓰기 불가 처리는 정본 `modules/context-artifacts.md` § Work Dir Resolution)
4. 실행 기록을 시작한다: `python3 "${FZ_PLUGIN_ROOT}/scripts/run_metrics.py" start --skill fz-plan --work-dir {WORK_DIR}`

### Gate 0: Work Dir Ready
- [ ] ⛔ 작업 폴더가 정해졌는가? (티켓 · 브랜치 · 기본 저장 날짜 폴더 · 저장 없이 진행 — 정본 § Work Dir Resolution)
- [ ] index.md 존재 확인 완료? (없으면 생성)

---

## Phase 0b: Context Loading
### 절차

1. **이전 세션 복원**: WORK_DIR 이 있으면 `index.md` 의 `## Essential Context` 를 읽어 결정사항 · 잔여 이슈를 이어받는다
2. **프로젝트 활성화**:
   - `mcp__plugin_fz_serena__activate_project` → LSP 서버 활성화
   - ⛔ **Serena 활성 기록 (F-534 — 첫 단계)**: 순서 · 기록 꼴 · 에러 전파 인용 · 이유는 `modules/tool-status.md` § Serena 활성 기록 — 이 스킬의 검사는 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --profile plan {WORK_DIR}` exit 0 이다(WORK_DIR 이 없는 세션은 건너뛰고 그 사실을 보고한다)
   - ⛔ **선택 도구 상태**: 위 tools.md 첫 줄 끝에 같은 줄로 붙인다(빠지면 검사 exit 1) — 형식 `modules/tool-status.md`(작업 폴더가 없으면 그 모듈의 화면 한 줄)
3. **대상 모듈 심볼 파악**:
   - `mcp__plugin_fz_serena__get_symbols_overview` → 작업 대상 파일 심볼 구조
   - `mcp__plugin_fz_serena__find_symbol` → 컴포넌트 탐색
   - `mcp__plugin_fz_serena__find_implementations` → 프로토콜 메서드 · 오버라이드의 구현 — `find_referencing_symbols` 는 호출 지점만 준다(F-535)

4. **이전 Discover 결과 로드** (티켓 폴더(WORK_DIR) 활성 시):
   - `{WORK_DIR}/discover/discover-journal.md` 읽기 → Landscape Map + Trade-off Table + Open Questions 복원
   - `{WORK_DIR}/discover/discover-plan.md` 읽기 → mid-pipeline discover 결과 (있으면)
   - **⛔ discover 결과는 "전제"가 아닌 "참고"**: plan은 discover의 경로 중 하나를 선택하거나, 새 경로를 설계할 수 있음
   - 🔒불변 조건만 plan의 제약으로 채택. 🔓가변 조건은 비용 비교 대상으로만 활용
   - Open Questions는 plan Phase 1에서 추가 탐색 대상
   - ⛔ **Scope Expansion**: discover 변경 대상의 상위 모듈/프로토콜에서 `get_symbols_overview` → 놓친 형제 타입/간접 소비자를 탐색 범위에 추가
5. **프로젝트 규칙**: 착수 전 `extract_project_rules.py` 원문 색인 1회 — 절차 · 레코드 형식 · 검증기는 `modules/project-rules.md`. `check_project_rules.py --check` 통과본의 `conflicts[]` 가 비지 않으면(지침끼리 모순) 이긴 쪽을 정하지 않고 사용자에게 1회 보고한다. 확정하지 못한 축은 코드 실측 1회로 보완하고, 안 되면 그 축의 제약을 적용하지 않는다고 적는다

### Gate 0b: Context Ready
- [ ] 프로젝트 활성화 완료?
- [ ] ⛔ Serena 활성 기록 + `check_evidence_slots.py --profile plan` exit 0? (WORK_DIR 없는 세션은 건너뜀을 보고)
- [ ] 대상 심볼 구조 파악?
- [ ] 이전 컨텍스트 로드 + 아키텍처 제약 추출·conflict 상태 확인? (각각 해당 시)

---

## Phase 0c: Constraint Probe Pre-flight

> Plan 핵심 차원이 primitive(CLI flag / config key / value enum / env precondition)에 의존하면 추측 위에 작성하지 않는다. 실측으로 가정 검증 후 차원 포함. 참조: `Plan-before-Probe 교훈`.

발동: 외부 primitive 의존 시 필수. 코드베이스 내부 패턴만 의존하면 스킵.

> **절차 본문**: `modules/plan-direction-preflight.md` Phase 0c 절 참조 (Level 3) — 3 절차(가정 추출 3 axes · 검증 분류 · probe 결과 통합). Phase 0c 발동 시 Read.

### Gate 0c: Constraints Verified for Plan
- [ ] primitive 의존 가정 모두 식별?
- [ ] 각 가정의 **3 axes** (존재 / 권한·경계 / 결과 contract) 모두 분류 완료?
- [ ] 미검증 axis는 Plan 차원에서 제외 또는 explicit assumption tag?
- [ ] probe 필요 시 `/fz-discover` 선행 완료?
- 미통과 시 → ⛔ Plan 작성 차단

---

## Phase 0.5: Direction Challenge

> **Default = action with proportional verification** (참조: `modules/lead-action-default.md`). verification escalation은 명시적 risk signal 발생 시에만.

발동: 새 아키텍처 결정이면 필수 / discover 로 방향이 정해졌으면 스킵 가능 / 단순 수정 스킵 (⛔ 미러링으로 신규 화면·컴포넌트 생성은 스킵 불가 — 45차). RECONSIDER · REDIRECT 가 풀리기 전에는 Phase 1 로 가지 않는다.

> **절차 본문**: `modules/plan-direction-preflight.md` Phase 0.5 절 참조 (Level 3) — 발동 조건표 4행 + 4 절차(아키텍처 대조 · 6관점 검토 · 방향 판정 · 판정 기록). Phase 0.5 발동 시 Read.

### Gate 0.5: Direction Validated
- [ ] 6개 관점 검토 완료?
- [ ] 대안 최소 2개 제시?
- [ ] 구조 결정별 대안 ≥2 + trade-off 기록? (답습/미러링이면 3축 — 45차)
- [ ] 방향 판정 (PROCEED/RECONSIDER/REDIRECT)?
- [ ] RECONSIDER/REDIRECT 시 사용자 확인?
- [ ] 구조/경계 포크 결단 시 유형 분류 — (가) 코드 read/grep으로 정답이 1개로 좁혀지는 엔지니어링 판단 → 확신 권고+근거+"이의 없으면 진행"(옵션 메뉴화 금지) / (나) 제품·디자인·팀 컨벤션 소유 → AskUserQuestion. ⛔ 경계(PR/커밋): plan 분할 제안=판단 입력≠경계 권위 (1커밋=1관심사+컴파일+1결정 trace). *[candidate: 2 session evidence]* (`modules/promotion-ledger.md` **L-14**, active:5세션(트랙 A — 원장이 canonical).)

---

## Phase 1: Deep Planning

> **프로젝트 규칙**: CLAUDE.md `## Architecture` 섹션을 따른다.
> **본문**: `modules/plan-deep-planning.md` 와 `templates/check-catalog-plan.md` 를 한 응답에서 함께 Read 하고 앞 문서의 절차 1 ~ 10 을 차례로 하고, 절차 11 표의 '때' 칸을 훑어 맞는 행만 더 한다(5a · 5b · 5c 포함 — 요구 분해 · Exhaustive Impact Scan a~g · 문서 확인 · 스트레스 테스트 · 경계 질문 · RTM · 계획 출력 · Transformation Spec · 파일 기록 · 점검 카탈로그 `templates/check-catalog-plan.md`). Step 은 `{WORK_DIR}/plan/steps.json` 에도 쓴다(`riskMatrix` 포함 — 1b 와 Phase 2 원장의 입력).

### 1a. 독립 플랜 띄우기 (GPT 켬 — 기본)

Phase 1 을 시작할 때 `bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" decide` 가 `run` · `config` 면 **백그라운드로** 한 번 띄우고 곧바로 계획을 세운다. 두 플랜은 서로를 보지 않는다.

```bash
FZ_GPT_ARTIFACT=plan FZ_WORK_DIR={WORK_DIR} "${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh independent-plan --requirement {요구 원문 파일} [--rules-index {원문 색인}] --repo {대상 레포} --deny {WORK_DIR} --keep-iso --arm gpt --run-id {run} --out-dir {WORK_DIR}/plan/gpt-independent
```

- 없어진 인자를 받았으면 띄우기 **전에** `modules/mode-gate.md` § 흐름의 알림을 전하고 그대로 띄운다
- 띄우지 않는 경우: `skip` · 승인된 상위 계획의 범위만 자르는 파생 계획(`[독립 플랜 없음 — 파생 계획]` · F-815)
- 입력 파일은 `~/.claude` 밖에 둔다(백그라운드 작업의 임시 폴더도 그 아래다) — `{WORK_DIR}` 아래에 쓴다(F-1292)
- 정문 exit 19(`GPT-ROUNDS:`) · 런처 exit 16(시간 초과)이면 다시 띄우지 않는다. `same-input` 이면 stderr 가 가리킨 직전 독립 플랜을 쓰고, 그 밖에는 `[독립 플랜 없음 — <사유>]` 를 남긴다 — 검증 미해결로 세지 않는다. stderr 에 `GPT-ROUNDS-ASK:` 줄이 있으면 그 질문을 Phase 3 승인 물음에 싣는다(F-1238)
- 요구 문서가 커서 기본 상한 1800초가 빠듯하면 처음부터 `--timeout <초> --experimental` 을 준다
- 독립 플랜이 없으면 1b 를 건너뛰고 Phase 2 는 기본 `verify` 다 — 근거 `references/rationale.md` § 독립 플랜 기본 on

### Gate 1: Plan Ready
언어 덮임 검사와 계획 문서 검사는 범위 파일과 `plan-final.md` 를 쓴 뒤 한 Bash 로 부른다(WORK_DIR 없는 세션은 부르지 않고 건너뜀을 보고한다). 둘 다 돌고, 이름과 rc 를 찍고, 하나라도 0 이 아니면 전체가 실패한다: `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --lang-cover {WORK_DIR}; a=$?; echo "lang-cover rc=$a"; python3 "${FZ_PLUGIN_ROOT}/scripts/plan_integrity_check.py" --plan-doc {WORK_DIR}/plan/plan-final.md; b=$?; echo "plan-doc rc=$b"; [ "$a$b" = 00 ]`

> **Why (H1)**: 영향 범위가 불완전하면 구현 시 예상 외 파일을 건드리게 되고, 리뷰에서도 범위 밖 변경을 놓친다.
- [ ] ⛔ Gate 0 (Work Dir Pre-flight) 통과했는가?
- [ ] 영향 범위 분석 완료?
- [ ] ⛔ 범위의 코드 언어를 심볼 도구가 덮는가? — 최종 readScope · writeScope 를 `{WORK_DIR}/plan/read-scope.txt` · `{WORK_DIR}/plan/write-scope.txt`(한 줄 1경로)로 다시 쓴 뒤 잰다(WORK_DIR 없는 세션은 건너뜀을 보고)
      Evidence: `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --lang-cover {WORK_DIR}` → exit 0 (1 = 그 언어를 켜고 상태 기록 첫 줄을 다시 적거나, 둘째 줄 이후에 `[Serena 미덮임 <언어, …> — <사유>]` 를 적는다 · 3 = 미판정, 통과 아님)
- [ ] ⛔ Exhaustive Impact Scan a~g 수행 완료?
  - [ ] 텍스트 전수 검색(Grep)으로 심볼 기반 결과와 대조했는가?
        Evidence: `{WORK_DIR}/evidence/impact-scan.md` 표에 심볼마다 한 행 — `| 심볼 | 글자 검색 | 심볼 도구 | 글자 검색에만 | 심볼 도구에만 |`(Grep 건수 · find_referencing_symbols ∪ find_implementations 건수 · 한쪽에서만 찾은 자리 수). 꼴은 마감 검사가 잰다
  - [ ] 각 진입점의 런타임 도달성을 검증했는가? (latent 표기 포함)
  - [ ] 기존 액션 패턴의 사이드이펙트/순서 의존성을 분석했는가?
  - [ ] 관련 파일의 dead code를 감지했는가?
  - [ ] ⛔ 모듈화 작업이면 소비자 코드 품질 스캔(e단계)을 수행했는가?
  - [ ] ⛔ import 제거 작업이면 Symbol Inventory(f단계)를 수행했는가?
  - [ ] ⛔ 호출 계약을 바꾸는 작업이면 시험 소비자(g단계)를 찾아 Step 에 배정했는가?
- [ ] API 문서 확인 완료? (새 API 사용 시)
- [ ] 기존 패턴과 일관성 확인?
- [ ] 구현 단계가 명확하게 정의?
- [ ] 설계 스트레스 테스트(Q1-Q6) 수행 완료?
- [ ] 소비자 영향이 식별되었으면 계획에 반영?
- [ ] 리팩토링 작업이면 Anti-Pattern Constraints 작성?
- [ ] ⛔ 새 SPM 패키지 생성이면 Chore Step 포함? (.gitignore .build, Package.resolved, pbxproj 등록)
- [ ] ⛔ 모듈화 작업이면 Concern Classification 수행? (각 public type의 관심사가 모듈 책임에 부합)
- [ ] ⛔ 패턴 변환 Step에 Transformation Spec 작성? (원본 스레드/에러/추상화/언어 제약 확인)
- [ ] ⛔ Transformation Spec의 기술적 주장에 [verified: source] 태그가 있는가? (Default-Deny)
- [ ] ⛔ "실행 스레드"가 Zero-Exception 규칙을 준수하는가?
- [ ] ⛔ 요청 파라미터 키 목록이 원본과 일치하는가?
- [ ] 구조 결정 옵션 테이블 포함 + 사용자 보고 제시? (답습/미러링이면 3축 필수 — 45차)
- [ ] ⛔ 계획 기록 완료? (티켓 폴더: 파일, 저장 없이 진행: 건너뜀)
- [ ] 플랜 산문의 수치 · 건수 · `경로:줄` 주장에 출처를 달았는가? (F-185 — WARN 은 차단이 아니다. 줄마다 `[verified: 출처]` 나 code-context 행 참조를 달거나 주장을 고친다)
      Evidence: `python3 "${FZ_PLUGIN_ROOT}/scripts/plan_integrity_check.py" --plan-doc {WORK_DIR}/plan/plan-final.md` → WARN 미검증 주장 {N}건 · WARN 대조값 없는 부재 주장 {M}건(같은 줄에 `[대조: …]` — 근거 `modules/cross-validation.md` § Negative-Result Gate). exit 1 은 막는다 — 뺀 항목에 알린 자리도 `## 승인 항목` 절도 없으면 그 절이나 `승인 항목: 없음 — <사유>` 한 줄을 적는다(F-1288)

> **Gate 증거 첨부** (H2 원칙 — self-check 보완): 결정론적 도구 출력이 있는 Gate 항목은
> `Evidence:` 행에 도구 결과 요약을 기록한다. self-check "완료?"보다 도구 출력이 신뢰할 수 있다.

---

## Phase 1.5: Swift Anti-Pattern Pre-block (Swift/iOS 프로젝트 한정)

> 발동: CLAUDE.md `## Architecture`가 Swift/iOS 지정 + Plan에 SwiftUI/Concurrency/패턴 변환 포함 시 필수. 비Swift/iOS는 스킵.
> 본문: `modules/stack-skill.md` § 언어 팩의 계획 전 점검 문서 (Level 3) — 3 원칙(P1 SwiftUI 결정 / P2 Concurrency isolation / P3 패턴 변환 보존) + 각 원칙 token + Few-shot.

### Gate 1.5: Swift Anti-Pattern Pre-block 통과
- [ ] Swift/iOS 프로젝트 + SwiftUI/Concurrency/패턴 변환 plan? (해당 시 계획 전 점검 문서 Read 후 진입)
- [ ] P1 SwiftUI 결정 명시? (owner / availability / View 책임)
- [ ] P2 Concurrency isolation 범위 결정? (scope / 병렬화 / continuation 정당화)
- [ ] P3 패턴 변환 시 원본 동작 보존? (스레드 / defer-await / enum catch)
- 1건 미해결 → ⛔ Phase 2 차단

> 발동 시 행동: 계획 전 점검 문서 Read + 플러그인 참조 문서의 역방향 트리거 절 강제 참조 + 3 원칙 점검표 통과 후 Phase 2 진입.

---

## Phase 1b: 독립 플랜 대조 (1a 를 띄웠을 때)

1. `python3 "${FZ_PLUGIN_ROOT}/scripts/plan_divergence.py" --claude {WORK_DIR}/plan/steps.json --gpt {out-dir}/gpt-{run}.json` 으로 차이표를 붙인다. 런처 옆 파일이 오염 · 실패를 말하면 exit 1 로 거부한다
2. 차이표의 결정 항목은 Lead 가 판정하고 사용자에게 보고한다. 모두 처분한 뒤 한 줄을 남긴다(작업 폴더가 없으면 건너뜀을 보고한다):
   `python3 "${FZ_PLUGIN_ROOT}/scripts/adoption_record.py" add --work-dir {WORK_DIR} --layer independent-plan --raised {결정 항목 수} --adopted {반영} --partial {일부 반영} --rejected {반영 안 함} --source plan/gpt-independent/gpt-{run}.json`

---

## Phase 0.7: Sprint Contract (요청할 때만)

사용자가 구현 전에 성공 기준을 따로 합의하자고 할 때만 연다 — 발동 조건 · 절차 · 양식 · 재생성 규칙은 `modules/sprint-contract.md`. 열지 않으면 이 절과 Gate 0.7 은 해당 없음이다. 번호는 이력상 이름이고 자리는 Phase 2 바로 앞이다. 입력은 여기까지의 계획과 방향 판정(Phase 0.5)이고, 합의본을 반영해 다시 만든 계획과 원장을 Phase 2 가 읽는다. 직전 decide 가 `skip` 이면 `[GPT 미사용 — 사유]` 로 대신한다.

### Gate 0.7: Sprint Contract Agreed

- [ ] GPT Sprint Contract 작성 완료? (`sprint-contract-gpt.md`)
- [ ] 모든 SC가 measurable + binary 판정 가능?
- [ ] anti_criteria 명시? (제거/리팩토링 작업 시)
- [ ] Lead 동의 (agree) 또는 modify 후 합의?
- 미통과 시 → ⛔ Phase 2 진입 차단

---

## Phase 2: Plan Validation

`modules/gates.md` 배선 1 과 `modules/mode-gate.md` 를 한 응답에서 함께 연다. 앞 문서는 통째로 열지 않고 `### 1. fz-plan — 생성` 절만 연다.

### 2.1 draft 원장 (WORK_DIR 이 있으면 — `modules/gates.md` 배선 1)

`{WORK_DIR}/plan/steps.json` 을 원장으로 바꾼다. ⛔ **이 단계가 없으면 원장이 생기지 않아 뒤의 게이트가 전부 헛돈다.** Phase 0.7 이 원장을 이미 다시 만들었으면 그대로 쓴다.
Step 의 `verify` 는 명령으로 판정하면 `{kind:'command', criterion, command, expect}`, 사람만 정할 수 있으면 `{kind:'manual', criterion}` 이다(세션이 실행해 잴 수 있으면 manual 이 아니다 — `modules/gates.md` § 사람 확인) — 명령 판정이 기대 표 · fixture 파일에 기대면 `pin: [경로]` 를 함께 싣는다(원장 `PIN:` · 승인 뒤 그 파일이 바뀌면 거부)(칸 정의 · 원장으로 옮기는 규칙은 위 배선 1). ⛔ 바꾸기 전 트리에서 이미 통과하는 명령은 변화를 재지 못한다 — 그런 Step 은 명령을 고친다. 고칠 수 없고 사람 판단이 남을 때만 manual 로 둔다.
```bash
python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" \
  --from-plan {WORK_DIR}/plan/steps.json --root {WORK_DIR} --out {WORK_DIR}/gates/plan.draft.md \
  [--impl-root {구현 트리}]
```
입력 파일은 `{steps:[…], rtm:[…]}` 객체 또는 steps 배열이다 — 다른 최상위 모양은 exit 2 다(F-346). 코드가 WORK_DIR 밖 형제 워크트리에 있으면 `--impl-root` 를 붙인다 — CHECK 는 `FZ_IMPL_ROOT` 로 그 트리를 받는다(F-347). 생성 뒤 나오는 `⚠️` 경고(제목 · 기준 토큰 · 체인 · 산출물 · RTM · MANUAL 사유)는 `modules/gates.md` 배선 1 이 정본이다 — 경고를 읽고 steps 를 고친 뒤 다시 만든다
`FZ_PLUGIN_ROOT`는 `scripts/resolve-plugin-root.sh`로 해석한다 — ⛔ 상대 경로(`scripts/…`)는 대상 레포에 그 파일이 없어 exit 2(인프라 통과)로 **조용히 강제력이 사라진다**.

### 2.2 다른 눈

직전에 `gpt-choice.sh decide` 한 줄로 가른다. 갈래마다 할 일은 `modules/mode-gate.md` § 누가 보나이고, 이 스킬에서 다른 것만 적는다.

- **GPT**: 계획(`verify`)과 원장(`verify-gates`)을 **동시에** 본다. 독립 플랜이 있으면 `verify` 자리를 resume 교차 `verify-cross` 가 맡는다. 호출은 `modules/fz-gpt-subcommands-core.md` § verify · § verify-gates 를 `ARTIFACT=plan` · `WORK_DIR={WORK_DIR}` 로 부른다
- **새 Claude**: `[GPT 미사용 — 사유]` 를 적고 `fz:plan-structure` 가 한 번 본다 — 브리프는 `modules/mode-gate.md` § 브리프 계획 눈. 원장의 게이트 판정은 그 브리프 4번과 Gate 2 의 사용자 확인이 맡는다
- 지적은 § 지적 닫기대로 닫는다. Critical 을 반영해 Step 이나 원장이 바뀌었으면 바뀐 계획을 한 번 더 보인다(새 Claude 는 그 한 번이 끝이고, GPT 의 상한은 `modules/cross-validation.md` § 재검증 라운드 상한)

**동시에 부르는 두 호출의 계약**

1. **불변 입력** — 두 호출은 같은 계획 · 같은 원장을 읽고 서로의 산출을 입력으로 쓰지 않는다. 호출 전에 파일을 확정한다
2. **별도 출력** — `plan/gpt-verify.json` · `plan/gpt-verify-gates.json`
3. **양쪽 완료 대기** — 두 로그에 종료 표시가 모두 나온 뒤 판정한다
4. **schema 검증 후 사용** — `--output-schema` 계약으로 받고, `verify-gates` 는 `gate_check.py --verdict-check` 까지 통과해야 판정이다(⛔ 게이트 수 ≠ 판정 수이면 미판정)

⛔ 호출 사이에 계획을 고쳤으면 다시 검증한다 — 옛 계획의 판정을 새 계획의 승인 근거로 쓰지 않는다.

**`verify-cross`** — 1b 차이표(`plan_divergence.py --out`)를 P_VERIFY 의 계획 본문 뒤에 붙여 `FZ_GPT_ARTIFACT=plan FZ_WORK_DIR={WORK_DIR} gpt-call.sh verify-cross --audit {감사}` 로 부른다. 독립 플래너 세션을 `resume --session-file {감사 sessionFile}` 로 이어 같은 Q1–Q8 · `gpt_review_schema` 로 검증한다(`modules/fz-gpt-subcommands-core.md` § resume 교차). 세션 파일이 없으면 기본 `verify` 다.

**`verify-gates` 의 계약** (draft 원장이 있을 때 — `modules/gates.md` 배선 1)

`verify` 를 대체하지 않고 **추가로** 부른다 — 게이트 판정 스키마에는 `issues` · `verdict` 가 없다. 절차: `modules/fz-gpt-subcommands-core.md` § verify-gates(`ARTIFACT=plan` · `WORK_DIR={WORK_DIR}` · `LEDGER={WORK_DIR}/gates/plan.draft.md`)
- 요구: 게이트마다 판정 1행. ⛔ **통과한 게이트도 표현**해야 N/N 대조가 성립한다
- ⛔ **사후 대조 의무** — 눈으로 하지 않는다: `python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --verdict-check {응답.json} {WORK_DIR}/gates/plan.draft.md --record {WORK_DIR}/gates/verified.json --prompt-file {verify-gates 프롬프트}`
  게이트 수·id 집합·중복·summary 합계를 판정한다. exit 1이면 재호출 1회(core § verify-gates 의 사후 검증 블록 — `FZ_GPT_RECALL=post-check` 는 그 라운드를 잇고 라운드를 쓰지 않는다) 후 **미판정으로 기록** — 조용히 통과시키지 않는다
- `--record` 는 통과한 응답이고 원장 본문이 프롬프트에 글자 그대로 있을 때만 accept 게이트의 계약(검증 해시 · PIN 내용 · RELEASE_PROCEDURE)을 기록한다 — revise 도 계약과 함께 기록하고(전체 원장이라 지문이 없어 fz-review 5.5 가 다시 싣는다) demote_to_manual 은 그 id 의 앞 기록을 지운다. 기록은 계약 해시로 대조하므로 같은 PIN 의 확정본으로 이어지고, fz-review 5.5 `--verify-scope` 가 이 기록으로 바뀌지 않은 게이트를 뺀다(F-826)
- 판정 축: measurement_fit(제목이 말하는 걸 측정하나) · noninteractive · rerunnable · determinism · side_effects
- `verdict: revise`는 CHECK/EXPECT 수정, `demote_to_manual`은 명령 판정 불가 — 억지 command보다 정직하다
- 게이트 수 ≠ 판정 수이면 **미판정**이며 통과가 아니다

### 2.3 검증 결과 기록 (항상)

- `{WORK_DIR}/plan/verify-result.md` 에 `눈: 1 — plan` · `- 계획 눈: {GPT | 새 Claude — 사유}` 두 줄과 verdict, 지적마다의 처분을 적는다. 돌려 봐야 아는 지적은 게이트를 더하고 `미확인 — 실행 필요 → {게이트 id}` 로 적는다. 티켓 폴더가 없으면 대화에 둔다

### Gate 2 전제조건
- 검증 verdict가 `approved` 또는 사용자 승인

---

## Phase 3: Feedback Integration
### 절차

1. **지적 닫기**: 심각도와 상관없이 지적마다 고침 · 닫음 · 물음 가운데 하나로 닫는다(`modules/mode-gate.md` § 지적 닫기). Critical 은 먼저 고친다

1b. **⛔ Scope Challenge (이슈당 필수)**: 지적을 계획에 반영하기 전에 `modules/scope-challenge.md` Q-S1~S4 로 `scope_disposition` 을 정한다. 요구가 리팩토링 · 치환 · 이관이면 Q-S5 도 본다.

2. **요구사항 일치 검증** — 항목마다 요구 원문(사용자가 고른 구성 포함)과 계획이 정한 하위 선택을 나란히 놓는다. 다르면 요구대로 바꾸거나 3 의 질문에 올리고, '고침' 표기는 요구 문장대로일 때만 쓴다 · 요구가 이름으로 든 파일이 어느 Step 파일 목록에도 없으면 같은 처분이다(F-651)

3. **사용자 의사결정** (AskUserQuestion) — ⛔ 질문문에는 결정마다 무엇이 사라지는가(기능 · 검증 단계 · 폴백) · 그 손실을 쟀는가(재지 않았으면 그렇다고 · 근거가 쓰임 수치뿐이면 '못 씀' 과 '안 시킴' 을 가르는 값싼 측정을 먼저) · 대안을 싣는다 — 결정의 이름 · 번호만 싣지 않는다. 답을 받은 뒤 찾은 손실과 계획의 '남는 틈 · 닫지 않았다' 가운데 사용자가 고를 것(완전성을 요구받은 과제면 남긴 틈 전부)도 이 질문에 다시 올린다(F-648). '닫지 않았다' 를 적기 전에 같은 문제를 푸는 기존 2차 계층(훅 · 강제 장치)을 저장소에서 한 번 찾는다(F-658). 선택지:
   - 수정 후 Phase 2 재검증
   - 현재 계획으로 구현 진행
   - 추가 논의
   ⛔ 옛 기능을 되살리거나 새 방어를 더하는 항목은 그 장면이 실제 앱에 나온 기록(사진 · 좌표)을 함께 싣는다. 장면이 없거나 재지 않았으면 추천 선택지는 보류나 제외다(F-1270).
   ⛔ Gate 2 절 WARN 줄은 질문 전에 재측정(F-1230) — `plan_integrity_check.py --plan-doc` 이 그 절의 미검증 주장 수를 따로 낸다.

4. **⛔ 계획 기록** (항상 — compact recovery 필수 + `/fz-code` Phase 0.4 핸드오프 소스인 `{WORK_DIR}/plan/` 파일):
   ⛔ **이슈 0건 승인이어도 이 기록은 발화한다.** `### Gate 2 전제조건`이 본 Phase보다 앞에 있어, 피드백이 없으면 본 Phase를 건너뛰어 `plan-final`이 생성되지 않는 경로가 생긴다.
   - **WORK_DIR 존재(티켓 폴더 또는 NOTASK)**: `plan-final.md` 를 고쳐 쓰고 `index.md` 를 갱신한다
     ⛔ 승인되면 `상태:` 줄을 바꾸고 `plan-final.md`·`plan/steps.json`·`gates/plan.md` 를 같은 내용으로 완전 재생성한다(해당 구역만 고쳐 쓰는 것도 허용 — 요구는 *결과가 단일 최신 상태*라는 것). 고친 자리 옆에 옛 내용을 남기지 않는다. 검토로 Step 의 파일이 바뀌었으면 `plan/read-scope.txt` · `plan/write-scope.txt` 도 다시 쓰고 Gate 1 의 언어 덮임 검사를 한 번 더 돌린다.

4.5. **⛔ 원장 확정** (draft 원장이 있을 때 — 절차 정본 `modules/gates.md`): 2.2 판정을 반영해 `gates/plan.draft.md` 를 `gates/plan.md` 로 복사한다. `revise` 는 CHECK · EXPECT 를 고치고 `demote_to_manual` 은 `MANUAL:` 로 바꾼다. 실행 게이트마다 `SIDE_EFFECTS: none|tmp|writes — <사유>` 를 선언한 뒤 순서대로 돌린다.
   ```bash
   G="${FZ_PLUGIN_ROOT}/scripts/gate_check.py"; L={WORK_DIR}/gates/plan.md      # ⛔ 상대 경로 금지 — 대상 레포에 파일이 없어 exit 2 로 떨어진다
   python3 "$G" --baseline-probe "$L"        # 무변경 트리 기준선. exit 1 = 바꾸기 전에 이미 통과하는 게이트 → 고치거나, 의도면 --allow-pass <id>
   # 손으로 쓴 판정 스크립트(PIN)가 있으면 확정 전에 고친 모형에서 본다: python3 "$G" --model-probe {모형 트리} "$L" · 못 만들면 --model-unseen {사유} --only {id}
   python3 "$G" --finalize "$L"              # 승인 도장(APPROVED_ORACLE_HASH). 기준선을 잴 수 없으면 --no-baseline <사유>
   python3 "$G" --set-state planned "$L"     # 승인 · 미착수 — /fz-code Phase 0.4 가 active 로 연다
   python3 "$G" --status "$L"
   ```
   WARN 의 TIMEOUT 은 실측 소요로 다시 정한다. 기준선 소요(실측)는 일정과 구현 진입 목록에 싣는다 — 늦게 재면 착수가 그만큼 밀린다(F-666).
   exit 별 행동 — `0` 진행 · `1` 미충족을 보고하고 진행(작업 중 정상 상태) · `2` 경로 · 인터프리터 문제를 경고하고 진행 · `3` **차단**(원장이 계약을 어겼다).

### Gate 2: Validation Passed
- [ ] Critical 이슈 모두 해결?
- [ ] 사용자 승인 완료? — 질문문은 Phase 3 의 3 꼴(F-648)
- [ ] 수정된 계획이 요구사항과 일치?

## 마감

저장하는 세션이면 `python3 "${FZ_PLUGIN_ROOT}/scripts/stage_close.py" plan --work-dir {WORK_DIR} --root {GIT_ROOT} -- --gate-issues "1 Evidence"={N}`. N 은 Gate 1 의 Evidence 대조가 계획을 고치게 한 건수이고, 대조를 돌지 않았으면 `=-` 이다. 도구 기록 · 언어 덮임 · 계획 문서 주장 · 새 Claude 의 심볼 도구 · 원장을 한 번에 재고, 모두 통과하면 실행 기록을 닫는다. exit 1 · 2 는 통과가 아니다 — `CLOSE` 줄이 가리킨 칸을 고쳐 다시 부른다. `SKIP` 줄은 완료 보고에 옮긴다.

---

## Few-shot 예시

```
BAD (구조 분해 부족):
## 계획: 새 OrderDetail 화면 추가
Step 1: OrderDetailRIB 만들기
Step 2: API 연동
Step 3: UI 구현
→ 영향 분석 없음, Step이 막연

GOOD:
## 계획: 새 OrderDetail 화면 추가
### 영향 분석
- 변경: HomeInteractor (라우팅), HomeRouter (child 추가)
- 생성: OrderDetail{Builder,Router,Interactor,ViewController}
- 참조: OrderRepository (기존), OrderUseCase (기존)
### Steps
Step 1: OrderDetailBuilder 생성 (DI: OrderRepository, ReceiptCacheUseCase)
Step 2: HomeRouter에 OrderDetail attach/detach 추가
Step 3: OrderDetailInteractor → OrderUseCase → OrderDetailPresenter 데이터 흐름
Step 4: OrderDetailViewController SwiftUI 기반 UI
### 리스크 매트릭스
| Q1 다중성 | OrderDetail이 여러 진입점(Home/Search/MyPage)에서 호출 | listener 프로토콜 통일 필요 |
```

```
BAD (실측 없는 제약 가정):
CLI flag 존재를 가정하고 Plan 차원에 포함 → probe마다 Plan 무력화·재작성 사이클.

GOOD:
Phase 0c에서 3 axes(존재 / 권한·경계 / 결과 contract) 분류 → 미검증은 /fz-discover 선행 후 차원 포함.
```

```
BAD (변환 스레드 미명시):
PromiseKit .done → async Task 변환에 스레드 명시 없음 → 원본 main queue 유실, UI regression.

GOOD:
Transformation Spec "실행 스레드: main(@MainActor)" + [verified] 태그 → 구현이 @MainActor 보장.
```

> 테스트 케이스 · 시나리오: `references/test-spec.md`

## Boundaries

**Will**: 요구사항 분해, 영향 분석, Serena 탐색, 구현 계획 출력, 계획 검증
**Will Not**: 코드 수정 (→ /fz-code), 빌드 실행 (→ /fz-code)

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| Serena 연결 실패 | Grep + Glob 폴백 | 수동 탐색 |
| Context7 실패 | WebSearch 폴백 | 문서 직접 검색 |
| 검증 실패 (GPT verify) | 새 Claude 의 계획 눈(2.2) | 못 띄우면 `[검증 불능 — 사유]` + 사용자 고지 |

## Completion → Next

Gate 2 · 마감 통과 후:
```bash
/fz-code "검증된 계획대로 구현해줘"
```
