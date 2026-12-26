---
name: fz-code
description: >-
  코드 구현 + 빌드 검증. 계획 기반 점진적 구현과 매 Step 빌드 검증.
  예: 구현해줘, 코드 짜줘, 만들어줘, 개발해줘 (비사용: 버그 수정 →fz-fix, 계획·설계 →fz-plan)
user-invocable: true
argument-hint: "[구현 대상 설명]"
allowed-tools: >-
  mcp__plugin_fz_serena__activate_project,
  mcp__plugin_fz_serena__find_symbol,
  mcp__plugin_fz_serena__get_symbols_overview,
  mcp__plugin_fz_serena__find_implementations,
  mcp__plugin_fz_serena__find_referencing_symbols,
  mcp__plugin_fz_serena__replace_symbol_body,
  mcp__plugin_fz_serena__insert_after_symbol,
  mcp__plugin_fz_serena__insert_before_symbol,
  mcp__context7__resolve-library-id, mcp__plugin_context7_context7__resolve-library-id,
  mcp__context7__query-docs, mcp__plugin_context7_context7__query-docs,
  mcp__plugin_fz_serena__get_diagnostics_for_file,
  LSP,
  Edit, Write, Read, Bash(xcodebuild *), Bash(cd *), Bash(grep *), Bash(python3 */scripts/*), Bash(*/scripts/gpt-choice.sh*)
metadata:
  provides: [code-changes]
  needs: [planning]
  intent-triggers:
    - "구현|코드.*(짜|작성|구현|만들|추가)|만들어|개발"
    - "implement|code|develop|build"
---

# /fz-code - 구현 + 빌드 검증 스킬

> **행동 원칙**: 검증된 계획을 기반으로 점진적으로 코드를 구현하고, 매 Step마다 빌드 검증을 수행한다. 빌드 성공을 확인한 후 다음 Step으로 진행한다.

## 개요

> ⛔ Phase 0 (Work Dir Pre-flight) → Step N 구현 → 빌드 검증 → (실패: 에러 수정 → 재빌드) → 다른 눈 → Gate 3 → 마감

- **Lead 가 모든 Step 을 직접 구현한다.** 크기에 따라 방식을 바꾸지 않는다 — 크면 Step 을 나눈다. 사용자가 생산을 워커에 맡기라고 정한 세션이면 그 지시가 먼저다: Step 수행만 넘기고 적용 · 게이트 · 판정은 Lead 가 한다(F-623)
- 만들지 않은 쪽의 검토는 한 번이다 — 바로 `/fz-review` 로 이어지면 그쪽이 맡는다(구현 절차 8.5 · 정본 `modules/mode-gate.md`)
- 전수 · 개수 · 부정 주장("0건" · "~뿐")을 산출물에 적으면 `modules/cross-validation.md` § Coverage Gate 를, 부정 주장에는 § Negative-Result Gate 도 적용한다. 앞의 것은 범위를, 뒤의 것은 도구가 찾을 수 있었는지를 본다

## 사용 시점

```bash
/fz-code "검증된 계획대로 구현해줘"
/fz-code "Step 1만 먼저 구현해줘"
/fz-code "빌드 에러 수정해줘"
/fz-code "Gate 3 통과 확인해줘"
```

## 모듈 참조

| 모듈 | 용도 |
|------|------|
| modules/build.md | 빌드 검증 |
| modules/execution-modes.md | 반복 한도(LOOP) |
| modules/context-artifacts.md | 티켓 폴더 기반 compact recovery + 산출물 전달 |
| modules/plugin-refs.md | Swift 플러그인 참조 (SwiftUI/Concurrency) |
| modules/rtm.md | RTM 상태 갱신 — Step 완료 시 Req-ID를 implemented로 |
| modules/code-transform-validation.md | 코드 변환 동등성 — BEC 절차 + 마찰 신호 (패턴 변환 시) |
| modules/uncertainty-verification.md | BEC fail-closed — [verified] 없는 주장 구현 전 검증 강제 |
| modules/lead-reasoning.md | Implication Scan — 제거/리팩토링 시 의미론적 완결성 |
| modules/system-reminders.md | Instruction fade-out 대응 — 트리거 기반 리마인더 |

## 스택 스킬 (있으면 쓴다 · 없어도 진행)

> 상태 줄의 `스택 스킬` 에 이름이 있거나 Swift 파일을 다루는 경우에만 `modules/stack-skill.md` 를 따른다(부르기 · 읽을 참조 · `## 스택 스킬 판정` 칸). 8.5 에서 새 Claude 를 띄우면 그 스킬이 요구하는 것 몇 줄을 `스택 스킬 요구 사항` 으로 브리프에 싣는다.

## ⛔ Phase 0: Work Dir Pre-flight

> 참조: `modules/context-artifacts.md` → "Work Dir Resolution" 섹션

**다른 단계보다 먼저 실행한다:**

1. 인자에서 `[A-Z]{2,6}-\d{2,5}` 패턴 추출
2. 패턴 있으면 → `{CWD}/{TICKET}/` 폴더 + index.md 생성 (없으면) + WORK_DIR 설정
3. 패턴 없으면 → 브랜치명 확인 → 없으면 기본 저장 — 날짜 폴더 `{CWD}/NOTASK-{YYYYMMDD}/` 를 선점하고 한 줄로 알린다(같은 날 겹침 · 저장하지 말라는 답 · 쓰기 불가 처리는 정본 `modules/context-artifacts.md` § Work Dir Resolution)
4. ⛔ **Serena 활성 기록 · 선택 도구 상태**: `modules/tool-status.md` § Serena 활성 기록대로 한다 — 앞 단계 기록을 이어 쓰는 조건도 거기 있다. 검사는 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --profile code {WORK_DIR}` — exit 1 이면 기록을 고친다. 저장 없이 진행하는 세션은 기록 · 검사를 건너뛰고 그 사실을 보고한다
5. 실행 기록을 시작한다: `python3 "${FZ_PLUGIN_ROOT}/scripts/run_metrics.py" start --skill fz-code --work-dir {WORK_DIR}`

### Gate 0: Work Dir Ready
- [ ] ⛔ 작업 폴더가 정해졌는가? (티켓 · 브랜치 · 기본 저장 날짜 폴더 · 저장 없이 진행 — 정본 § Work Dir Resolution)
- [ ] index.md 존재 확인 완료? (없으면 생성)
- [ ] ⛔ Serena 활성 기록 + `check_evidence_slots.py --profile code` exit 0? (위 4 · WORK_DIR 없는 세션은 건너뜀을 보고)

---

## Phase 0.4: Plan Handoff Preflight

> 발동: plan 기반 구현 해당 시. 탐색·단순 수정은 스킵.
> ⛔ **Phase 0.5보다 먼저 실행** — Phase 0.5의 token 스캔과 아래 구조 검사가 이 복원 결과를 입력으로 받는다. 이후 절차에서 plan을 다시 로드하지 않는다(모든 복원 시도를 여기서 종료).

1. **승인 plan 복원** — 아래 순서로 첫 성공을 채택한다:

   | 모드 | 소스 |
   |------|------|
   | 동일 세션 연속 | 대화 컨텍스트 (별도 로드 불요) |
   | 티켓 폴더 / NOTASK | `{WORK_DIR}/plan/plan-final.md` (WORK_DIR은 Gate 0에서 결정) |

   전 소스 실패 시 → plan 없는 구현으로 진행하되 **그 사실을 보고**한다 (차단 아님).

2. **plan 구조 검사** (마찰 신호 — ⛔ Gate 차단 아님):
   복원된 plan의 **작업 범위**(변경 파일·Step 기준)가 아래 요소를 건드리면 대응 결정이 plan에 있는지 확인한다.

   | 작업 범위에 포함 | plan에 있어야 하는 결정 |
   |------|------|
   | SwiftUI View (CLAUDE.md 아키텍처 절이 Swift/iOS 프로젝트를 지정하는 경우) | owner / availability / View 책임 |
   | Concurrency (`actor`·`@MainActor`·async — CLAUDE.md 아키텍처 절이 Swift/iOS 프로젝트를 지정하는 경우) | isolation 범위 |
   | 패턴 변환 (마이그레이션·치환) | 원본 동작 보존 |

   누락 시 → 마찰 신호 **"plan 계약 미충족"** 보고 후 계속 (판단은 사용자).
   ⛔ 이 검사는 D/E/F/G token 발견 여부와 **무관하게** 실행한다 — 결정이 빠진 plan은 token도 없으므로, token 게이팅 하에 두면 검사가 스스로 비활성화된다.
3. **원장 착수** (`{WORK_DIR}/gates/plan.md` 가 `STATE: planned` 일 때 — fz-plan 4.5 가 승인·미착수로 남긴 원장): `python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --set-state active {WORK_DIR}/gates/plan.md` — 착수는 증명 불요. ⛔ planned 인 채로는 6.4 `--only` 가 exit 3 으로 거부된다(착수 전 원장에는 증거를 쓰지 않는다).

---

## Phase 0.5: Swift Pattern Pre-detection (Swift/iOS 프로젝트 한정)

> 발동: CLAUDE.md `## Architecture`가 Swift/iOS 지정 + **Phase 0.4에서 복원된 plan**에 D/E/F/G/H token 1건 이상 발견 시. 비Swift/iOS는 스킵.
> (token 게이팅은 `swift-pattern-detection.md` Read라는 **비싼 스캔**만 제어한다. 경량 구조 검사는 Phase 0.4가 무조건 수행.)
> 본문: `modules/swift-pattern-detection.md` 참조 (Level 3) — 5 원칙(D SwiftUI / E Concurrency / F 위험 패턴 / G 패턴 변환 / ⚠️H figma 대조 *candidate*) + 각 원칙 token + 발동 행동 + Few-shot. **G는 Phase 1.5 P3와 mirror로 cross-skill consistency 보장**.
> ⛔ **visual oracle 승격 token**: plan 에 `제스처` · `gesture` · `UIViewRepresentable` · `hitTest` · `ZStack` 이 있으면 그 Step 은 visual oracle 이 **필수**다(구현 절차 2 의 □ 항목 · Gate 3) — 이 token 들은 D~H 어디에도 없어 UI Step 이 약한 게이트로 남았다 (F-230)
> ⛔ **H 발동 token은 plan 어휘가 아니라 작업 성격**: figma 노드 조회 · UI 수치(spacing/padding/gap/size/radius/opacity) 작성·수정 · 색/폰트 토큰 지정 · 디자인 검수 대응 — plan에 명시가 없어도 이 작업을 하면 발동한다 (H만 단독 발동해도 모듈 Read).

### Gate 0.5: Swift Pattern Pre-detection 통과
- [ ] Swift/iOS 프로젝트? (아니면 skip)
- [ ] `modules/swift-pattern-detection.md` Read 완료? (D/E/F/G/H 원칙 5개 token 스캔)
- [ ] 발견된 trigger 모두 plugin-refs.md 매칭 + 대응 명시?
- [ ] F (위험 패턴) 발견 시 안전성 메커니즘이 step에 포함?
- [ ] G (패턴 변환) 발견 시 원본 동작 보존이 step에 명시?
- [ ] ⚠️ H (figma 대조) 발견 시 축 분류 후 방법 선택? *(candidate — 강제 X, 미충족은 기록만)*
- 미통과 시 → ⛔ 구현 절차 진입 차단 (H 제외)

발동 시 행동: trigger 매칭 결과를 `{WORK_DIR}/code/phase-0.5-detection.md`에 기록 (티켓 폴더(WORK_DIR) 활성 시).

---

> **임의 판단 금지**: 코드와 문서를 열면 풀리는 것은 확인하고 쓴다. 사용자만 아는 것은 추측으로 채우지 않고 AskUserQuestion 으로 묻는다.
> 이유: 추측 기반 판단은 리뷰에서도 잡히지 않는 미묘한 동작 변경을 만든다.

## 구현 도구 선택 기준

| 상황 | 도구 | 비고 |
|------|------|------|
| 기존 함수/메서드 수정 | `mcp__plugin_fz_serena__replace_symbol_body` | 심볼 단위 정밀 수정 |
| 새 메서드/프로퍼티 추가 | `mcp__plugin_fz_serena__insert_after_symbol` | 기존 심볼 뒤에 삽입 |
| 파일 시작에 코드 추가 | `mcp__plugin_fz_serena__insert_before_symbol` | import 등 |
| 심볼 이름 변경 | 정의부 `Edit` + `find_referencing_symbols`(호출) ∪ `find_implementations`(구현) ∪ `Grep` 전수로 소비자를 열거한 뒤 개별 치환 | ⛔ `rename_symbol` 은 배선에서 뺐다 — dry-run 실측에서 프로토콜 메서드 이름 변경 시 편집 대상이 **선언 1파일뿐**이고 conformance 구현부를 빠뜨렸다(빌드 파손) |
| 새 파일 생성 | `Write` | 파일 헤더는 대상 저장소 지침(`CLAUDE.md` 등)의 규칙을 따르고, 규칙이 없으면 같은 폴더의 기존 파일 헤더를 따른다 |
| 단순 텍스트 수정 | `Edit` | 간단한 인라인 수정 |

---

## 구현 절차

> **프로젝트 규칙**: CLAUDE.md `## Architecture` 섹션을 따른다.

1. **티켓 폴더 컨텍스트 로딩** (티켓 폴더(WORK_DIR) 활성 시):
   - plan-final: **Phase 0.4에서 복원된 것을 사용** — ⛔ 여기서 다시 로드하지 않는다 (늦은 로드는 Phase 0.4/0.5의 검사를 건너뛴 뒤 plan을 얻는 순서 역전을 만든다)
   - `{WORK_DIR}/plan/direction-challenge.md` 읽기 → 방향 판정 + 대안 비교 (있으면)
   - `{WORK_DIR}/discover/discover-journal.md` 읽기 → 제약 조건 복원 (있으면)
   - `{WORK_DIR}/discover/discover-code.md` 읽기 → mid-pipeline discover 결과 (있으면)
   - `{WORK_DIR}/code/progress.md` 읽기 → 진행 상태 복원 (있으면)
   - 최신 `{WORK_DIR}/code/step-N.md` 읽기 → 마지막 구현 상세 (있으면)

1.6. **⛔ Scope Expansion 확인** (discover 결과 + plan-final.md 모두 존재 시):
   - plan-final.md의 영향 범위 파일 목록 vs discover journal의 언급 범위 비교
   - plan 영향 범위가 discover 범위보다 **좁으면** → ⚠️ 마찰 신호 "시야 축소 위험" 보고
   - plan이 discover보다 넓거나 같으면 → OK (Scope Expansion 작동 확인)

2. **계획의 각 Step을 순서대로 구현** — 첫 Step 전에 점검 카탈로그 `templates/check-catalog-code.md` 를 Read 하고 Step 산출물에 대 본다. 화면이 바뀌는 일이면 이때 수정 전 사진을 찍는다(`{WORK_DIR}/evidence/` · 계획의 첫 Step 이 찍었으면 그것) — 고친 뒤에는 얻을 수 없다. 못 찍으면 사유를 적는다. MANUAL 기록 게이트에 들어가기 전에는 `modules/gates.md` § 사람 확인 4 · 5
   - 각 Step 완료 시 확인 (다음 Step 전제조건):
     - □ 빌드 성공 (modules/build.md)
     - □ 시그니처 변경 시: conformance 보존 확인 (`find_referencing_symbols`)
     - □ 타입 변경 시: caller 1개 샘플 확인 (의도대로 호출되는지)
     - □ UI · 제스처 · 애니메이션 Step 이면 visual oracle — 앱을 띄워 그 화면을 보고 사진을 수정 전 사진 옆에 둔다(launch_app_sim + screenshot 또는 실기기 · 범위는 `modules/build.md` Gate 체크리스트). 빌드 · 정적 검사 통과는 완료가 아니다. 못 보면 그 Step 은 **미충족**으로 남긴다(원장은 MANUAL · 사유 `기계화 불가` — `modules/gates.md` § 원장 운용 규율) (F-230: 검증 6단계를 다 통과했는데 화면에서는 아무 일도 없었다)
     - □ Bash · python 인라인 편집이면 `git diff` **본문**(`--stat` 아님)을 읽고 삽입 앵커가 1회인지 확인 (F-231)
     - □ 소비자를 정본에 맞추는 Step 이면 먼저 정본 안에서 같은 대상을 말하는 진술끼리 맞는지 본다 — 정본이 두 말을 하면 정합 작업이 그 모호함을 소비자로 복제한다 (F-121)
   - ⛔ RTM 갱신: 해당 Step의 Req-ID를 `implemented`로 갱신 (참조: modules/rtm.md)

3. **구현 마찰 감지** — 계획과 어긋나는 사실이 나오면 `마찰: <신호> — <파일:심볼> · <현상> · 계획 재검토 예|아니오` 로 적고 계속한다. Gate 3 전에 모아 보고한다.
   멈추고 묻는 것(질문의 머리표: 마찰 정지)은 셋뿐이다: 되돌릴 수 없는 일 · 승인된 범위를 벗어나는 일 · 사용자만 아는 입력(`modules/lead-action-default.md` § Genuine-Need Pause). 아래 표의 **묻는다** 는 여기에 드는 신호다.

   | 신호 | 감지 기준 | 할 일 |
   |------|----------|------|
   | 원본 미존재 추가 | 리팩토링 · 마이그레이션인데 원본에 없던 파라미터 · 로직 · 타입을 더하려 한다. 기본값(nil)이 있는 optional 을 명시로 채우는 것도 든다 | **묻는다** — 원본 동작이 바뀐다 |
   | 원본 버그 발견 | 옮기던 원본에서 죽은 코드 · 닿지 않는 분기 · 잘못된 순서를 찾았다 | **묻는다** — "원본과 같다" 로 덮지 않는다 |
   | 핵심 시나리오 보류 | 고치려던 버그의 재현 경로 하나가 "다음 PR" 로 밀렸다(경합 일부만 해결 등) | 그 경로에서 원래 버그가 나면 이번에 고친다. 못 고치면 **묻는다** |
   | 관찰 보고 의무 | 지시 밖의 설계 문제를 보았다 | 고치지 않고 [함의-B] 로 적는다(`modules/lead-reasoning.md` §5). 같은 꼴이 3곳+ 면 관례로 보고 넘어간다 — 단, 같은 RIB scope 의 Component 가 주입하는 dependency 를 Interactor 가 다시 만들면 적는다 |
   | 관례 역방향 | 내가 도입하는 관용구 · 격리 단언 · 헬퍼 우회가 같은 종류 자리(같은 override · 콜백 · 생명주기 지점)에서 몇 번째인지 N/M 으로 센다(분모 = 그 자리를 grep 한 수) | 분자가 1(나 혼자)이면 적는다. 저장소 전체 빈도로 대신하지 않는다 — 전체 59회여도 그 자리에서는 1/1 일 수 있다(F-174) |
   | 코드 반복 | 복사-수정 3회+ · 이번 변경이 만든 헬퍼의 본문이 다른 추가 줄에 다시 나오면 1회라도(`check_moved_code.py {BASE} WORKTREE` 의 `DUP-ADDED` · F-172) | 한 곳으로 모은다 — 내 편집이 만든 중복 정리는 drive-by 가 아니다 |
   | 분기 폭증 · 판별 로직 | 같은 대상의 분기가 3개+ · 부르는 쪽에 "어떤 X 인지" 가리는 코드가 생겼다 | 추상화가 변형을 담지 못했다 — 구조를 바꾸는 안을 함께 적는다 |
   | 우회 · 잔존 패턴 | 계획에 없던 우회 코드 · 계획이 금지한 패턴이 남았다 | 우회는 까닭을 적고, 금지 패턴은 없앤다 |
   | 구조적 잔존물 | 지운 대상 때문에 있던 구조(override init · stored property · convenience init · DI 용 protocol)가 남았다 | 존재 이유가 사라졌는지 `find_referencing_symbols` 로 보고 지운다(`modules/lead-reasoning.md` §7) |
   | 모듈 경계 위반 | 모듈에 넣는 타입에 도메인 이름 · 하드코딩 UI 문자열 · 모듈이 쓰지 않는 pass-through 가 있다 | 계획의 Concern Classification 과 대조한다 |
   | 시그니처 변경 | 프로토콜 요구사항인 메서드를 바꿨다 | 선언부도 고친다. Swift 기본값 파라미터는 적합성을 만족시키지 않는다(오버로드 필요) |
   | import 더하기 · 빼기 | 지운 모듈의 타입이 남았다 · 더한 모듈의 심볼이 이 파일에 0건이다 | Grep 으로 확인한다. 형제 파일의 import 는 이 파일의 근거가 아니다 |
   | 영속 저장 | UserDefaults · Keychain · CoreData 에 쓴다 | 앱을 다시 켠 뒤에도 남아야 하는 값인지 본다. 외부 시스템이 정하는 값(A/B 배정 등)은 저장하지 않는다 |
   | 검증 유보 | "나중에 전환" · "추후 적용" 주석으로 지금 구현을 정당화한다 | 정말 지금 안 되는지 SDK · API 를 먼저 확인한다 |
   | 주석-코드 불일치 | 범용 코드에 특정 기능 주석 · 주석은 "같은 조건" 이라는데 코드는 조건을 여럿으로 나눠 쓴다(F-286) | 코드에 맞게 고친다 — 뒤의 것은 조건을 한 곳으로 모으라는 신호이기도 하다 |
   | 외부 지적 | 리뷰어 · 도구의 지적을 받았다 | 시그니처와 기존 패턴을 연 뒤에 받거나 닫는다(`modules/cross-validation.md` § External Feedback Gate). 근거의 무게는 코드 · 런타임 사실과 사용자 결정이 먼저다. 내가 쓴 계획이 코드와 부딪치면 계획을 고친다 — 파일이 늘거나 빠지면 결정 표의 이유 문장도 새 목록에 다시 대 본다(`plan_integrity_check.py --plan-doc` 의 `낡은 근거`) |

   표에 없는 것은 정본이 따로 있다 — 비동기 · 네트워크 · UI 패턴 변환의 어긋남은 `modules/code-transform-validation.md` 의 마찰 신호 표, 싱글톤 · 콜백 · 기본값 · SDK 래퍼 · Task 안 쓰기 같은 동시성 함정은 `modules/safety-audit.md`. 후보 신호(권장 · 묻거나 막지 않는다)는 `references/friction-candidates.md`.

   **잔존 패턴 사전 검사** (Anti-Pattern Constraints가 있는 Plan에서만):
   Plan에 Anti-Pattern Constraints 테이블이 포함된 경우, 구현 시작 전 + 각 Step 완료 후에
   해당 Grep 패턴으로 코드베이스를 검사합니다.

   ```
   절차:
   1. Plan의 Anti-Pattern Constraints 테이블에서 "검증 Grep 패턴" 컬럼 추출
   2. 각 패턴에 대해 Grep 실행 (대상: 변경 파일 + 관련 모듈)
   3. 매칭 발견 시 → 우회 · 잔존 패턴 신호로 적는다
   4. 모든 잔존 패턴이 제거/대체될 때까지 해당 Step 완료 불가
   ```

4. **API 문법 확인** (불확실할 때 + SDK 래퍼 작성 시 필수):
   - `mcp__context7__query-docs` → 정확한 문법/시그니처
   - `/sc:sc-explain` → API 사용법 설명 (도구 목록에 있으면 쓴다)
   - **SDK 래퍼 원칙**: 래퍼 함수의 모든 파라미터가 내부 SDK 호출에 전달되는지 확인. SDK에 해당 파라미터를 받는 오버로드가 있는지 반드시 검증

5. **정리**: 과한 추상화와 중복은 8.5 의 구조 눈이 본다. `/simplify` 는 에이전트 넷을 띄우므로 사용자가 부를 때만 돈다

6. **매 Step 완료 후 빌드 검증**: 참조 `modules/build.md`
   - 플러그인 저장소를 고치는 경우에만 빌드 대신 `guides/skill-testing.md` § Step 경계 검사를 돈다
   - 마커 누출: `python3 "${FZ_PLUGIN_ROOT}/scripts/check_marker_leak.py" --repo {GIT_ROOT} --base {base}` — exit 1 이면 대상 저장소 주석에 들어간 fz 마커(⛔ · ✅ · **강조**)를 그 저장소 주석 관례로 바꾼다 · 2 는 UNRUN(통과 아님) (F-175)
   - 대체 Step 이면: `python3 "${FZ_PLUGIN_ROOT}/scripts/call_set_diff.py" {레거시 파일} {신규 파일}` — `LEGACY-ONLY` 호출마다 옮겼는지 · 일부러 뺐는지 Step 기록에 적는다. 이 도구는 두 파일의 호출 집합만 보므로, 대체 대상이 닿던 기능의 종착 함수를 부르는 기존 호출부(형제 진입점)도 모두 찾아 기기 · 상태 분기를 새 경로와 대조한다 (F-126)

6.3. **⛔ Behavioral Equivalence Check** (Transformation Spec이 있는 Step 완료 후):
   - Plan의 Transformation Spec 로드 → 원본 코드 Read
   - Spec "실행 스레드" ↔ 구현의 Task/@MainActor 대조
   - Spec "에러 처리" ↔ 구현의 catch 분기 수 + 패턴 대조
   - Spec "추상화 수준" ↔ 구현 줄 수 대조
   - 불일치 → 마찰 보고 → 사용자 확인. 참조: `modules/code-transform-validation.md`
   - ⛔ Spec "실행 스레드" ↔ @MainActor: Zero-Exception 기계적 확인. 원본 main queue → After @MainActor 보장 (범위는 필요 문장에만 한정 — `code-transform-validation.md` Scope Minimality 단서)
   - ⛔ Spec "요청 파라미터" ↔ 키 목록: 추가/삭제 0건 확인
   - ⛔ [verified] 태그 확인 (fail-closed): Spec에 [verified] 없는 주장 → 구현 전 검증 강제 (uncertainty-verification.md)

6.4. **⛔ 게이트 판정** (원장이 있을 때 — `modules/gates.md` 배선 2):
   Step 완료 선언 **전** 해당 Step 게이트를 실행한다. 실행 게이트가 실패면 다음 Step으로 진행하지 않는다. MANUAL 미충족은 막지 않는다 — 다음 Step 으로 가고 사람 확인은 PR 마감에 한 번 묶는다(`modules/gates.md` § 사람 확인).
   ```bash
   G="${FZ_PLUGIN_ROOT}/scripts/gate_check.py"                     # resolve-plugin-root.sh 로 해석
   A="$(python3 "$G" --affected-by {이 Step 이 바꾼 파일,…} {WORK_DIR}/gates/plan.md | sed -n 's/^AFFECTED: //p')"
   python3 "$G" --only "{StepID}${A:+,$A}" {WORK_DIR}/gates/plan.md   # ⛔ 해당 Step 게이트 + 바뀐 파일이 근거인 앞 게이트
   python3 "$G" --set-state ready_for_review {WORK_DIR}/gates/plan.md   # 전 Step 완료 시 · MANUAL 이 남았으면 PR 마감의 확인 뒤
   ```
   `--affected-by` 는 바뀐 파일의 경로 · basename(`.py` 는 import · `-m` 모듈 이름도)을 CHECK · CRITERION · PIN 에 담은 **충족** 게이트 id 를 낸다(읽기 전용) — 뒤 Step 이 앞 Step 게이트의 근거 코드나 공유 스크립트를 바꿔도 그 게이트가 다시 돈다(F-349 · F-552 · F-1214)
   - 버그 수정 Step 이면 **변이 셀**: 수정의 핵심 호출을 지운(되돌린) 사본에서 그 Step 테스트가 FAIL 하는지 한 번 잰다 — 통과하면 테스트가 수정을 보지 않는다(F-447 · 정본 `modules/gates.md` § 원장 운용 규율). hunk 가 여럿이면 hunk 마다 따로 되돌려 기대는 테스트 · 재현 관측이 없는 hunk 는 빼거나 사용자 선택지로 올리고(F-702), 수정의 핵심이 식이면 그럴듯한 오구현 변이도 1개 이상 돌려 살아남으면 그것을 죽이는 케이스를 더한다(F-707)
   - 자유 꼴 입력(셸 명령 · 매니페스트 · 경로 · 문서)을 해석하는 검사는 **허용 목록**이다 — 확인한 꼴만 판정하고 나머지는 미판정 한 줄로 낸다. 거부할 꼴을 하나씩 막으면 다음 리뷰에서 이웃 꼴이 다시 나온다. 셀은 입력 모양 축(경로 모양 · 따옴표 꼴 · 방언 · 읽기 실패 · 주석 · 중첩 · 중복 · 0개)마다 판정이나 미판정을 단언한다(F-961)
   - 게이트를 오탐으로 판정하면 그 게이트가 잡은 대상 집합을 새 기준으로 **전수 재분류**해 건수(분모)를 보고하고, 계획이 `파일:줄` 로 지목한 항목은 `git diff` 로 하나씩 확인해 Step 기록에 적는다(F-236: '과잉 55건' 안에 진짜 갭 1건이 섞여 있었다)
   ⛔ **상대 경로 금지** — 설치된 플러그인에서는 대상 레포에 `scripts/gate_check.py`가 없다. exit 2(인프라 통과)로 떨어져 강제력이 조용히 사라진다.
   - 원장 부재 → no-op (기존 경로 무회귀) · `ROOT:` 불일치 · `STATE: closed` · `STATE: planned` → exit 3 (`planned` 는 Phase 0.4 착수 전환 누락)
   - `--set-state`는 **전 게이트 충족 시만** 전진한다 — 실행 게이트만 통과하고 MANUAL이 미확인이면 거부된다

6.5. **⛔ 아티팩트 기록** (항상 — compact recovery 필수):
   각 구현 Step 완료 후 진행 상태를 기록한다.
   - 티켓 폴더(WORK_DIR) 활성: `{WORK_DIR}/code/step-{N}.md` + `progress.md` + `index.md` 업데이트. Step 기록은 그 Step 이 끝날 때 쓰고, 재지 않은 값은 적지 않는다 — 끝에 한꺼번에 만든 기록은 마감이 막는다(F-1342)
   - ⛔ `step-{N}.md` 에 `## 기각한 위험` 절 — 구현 중 검토하고 기각한 위험마다 ``- `R-n` — <기제 이름> · 근거: <기각 근거> · 재현: <재현 경로>`` 한 줄, 없으면 `없음` 한 줄. fz-pr 이 행을 PR 본문으로 옮기고 `check_pr_template.py --risks` 가 그 이송을 잰다(F-523 — "드문 경우" 로 넘긴 위험이 Step · 리뷰 · PR 어디에도 남지 않아 리뷰어가 같은 기제를 다시 찾았다)
   - ⛔ `step-{N}.md` 에 `## 같은 판정에 닿는 다른 입력 꼴` 절 — 이 Step 이 새로 넣은 판정 · 분기마다 같은 판정에 닿는 다른 입력 꼴(인자 꼴 · 울타리 · ID 자릿수 · 병렬 · 상태 조합 중 해당)을 목록으로, 없으면 `없음 — <사유>` 한 줄. 셀은 이 목록에서 고른다(F-1051 — Step 검사가 작성자가 떠올린 입력 꼴만 쟀다)
   - ⛔ `step-{N}.md` 에 울타리 밖 `경계:` 줄 — 플러그인 저장소의 Step 경계 검사 결과를 `--step rc=<N>` · `전체 <커밋>`(그 커밋 트리의 전체 health-check 로 넘김) · `해당 없음 — <사유>`(플러그인 저장소 작업이 아님 등) 중 하나로 적는다. 앞 Step 결과로 넘겨 짚지 않는다 — 바꾼 파일이 다르면 선택도 다르다(F-1075). 전체 health-check 는 같은 머신에서 다른 무거운 실행(게이트 묶음 · 다른 점검)과 겹치지 않는다(F-1285)
   - ⛔ `step-{N}.md` 에 `## 되돌리면 실패하는 시험` 표 — `| 더한 줄 | 시험 | 본 결과 |`. 더한 앱 줄마다 되돌린 사본에서 새 시험이 실패한 기록을 적는다(F-1302 — 새 시험 셋이 옛 구현에서도 통과했다). 더한 줄 칸은 `파일:줄` 이고 뒤 Step 이 줄을 밀었으면 `파일 — <그 줄의 글>` 이다. 결과 칸은 `실패` 를 본 기록이다(`실패하지 않음` 은 아니다). 못 지키는 줄은 `못 지킴 — <사유>`, 표 대신이면 `없음 — <파일 이름과 사유>`(이름을 댄 파일만 면제한다)
   - 측정 · 렌더 · 파서 도구를 더한 Step 에는 `메모리 검색: <낱말> → <파일 | 0건>` 줄을 적는다(F-1242)
   - 위 칸은 마감(9)이 Step 마다 잰다. 되돌림 표와 메모리 검색 줄은 `review/diff.patch` 가 있는 마감(보통 fz-review)이 작업 전체 diff 와 대조한다. 그 Step 이 새 판정 · 분기를 넣었으면 저장 직후 `check_evidence_slots.py --step-artifact {WORK_DIR}/code/step-{N}.md` 로 먼저 재도 된다
   형식 참조: `modules/context-artifacts.md`

7. **요구사항 부합 검증** (선택 — 3+ Step 구현에서만):
   - Lead 가 현재까지의 구현을 계획의 Step 목록과 대조해 부합하는지 확인
   - 조건: 전체 Step이 3개 이상인 구현의 중간 지점에서 실행
   - 목적: 방향 이탈 조기 발견 → 토큰 낭비 방지

8. **빌드 실패 기록**: 빌드나 시험이 한 번이라도 실패했으면 그 Step 의 `code/step-{N}.md` 에 오류 원문 한 줄 · 원인 · 고친 자리를 적는다(WORK_DIR 이 없으면 대화에 남긴다)

8.5. **⛔ 다른 눈** (모든 Step 구현 뒤 · Gate 3 전 — 정본 `modules/mode-gate.md`):
   - **바로 `/fz-review` 로 이어지면**(승인된 파이프라인 · 사용자의 요청) 여기서 부르지 않는다. 그쪽이 같은 diff 를 처음부터 본다 — 마지막 `step-{N}.md` 에 `눈: fz-review 로 넘김` 한 줄을 적는다
   - **여기서 끝나면** 정본대로 한 번 본다 — diff 와 눈의 수 · 누가 보는지는 § 몇 명이 보나다. `gpt-choice.sh decide` 가 GPT 를 가리키면 `/fz-gpt check "구현 코드 교차 검증"`, 못 쓰면 `[GPT 미사용 — 사유]` 를 적고 새 Claude 코드 눈이다. `eyes` 2 면 구조 눈을 동시에 띄운다
   - 지적은 § 지적 닫기대로 닫고, 고친 줄은 § 몇 명이 보나의 재확인 명령으로 잰다. 마지막 `step-{N}.md` 에 눈 줄과 지적마다의 처분을 적는다

9. **마감** — 저장하는 세션이면 `python3 "${FZ_PLUGIN_ROOT}/scripts/stage_close.py" code --work-dir {WORK_DIR}`. 도구 기록 · Step 산출물 칸 · 새 Claude 의 심볼 도구 · 원장을 한 번에 재고, 모두 통과하면 실행 기록을 닫는다. exit 1 · 2 는 통과가 아니다 — `CLOSE` 줄이 가리킨 칸을 고쳐 다시 부른다. `SKIP` 줄은 완료 보고에 옮긴다

### 빌드 실패 대응

참조: `modules/build.md` — 에러 유형별 대응표, 빌드-수정 반복 패턴

에스컬레이션 래더 적용 (참조: `modules/execution-modes.md` § 에스컬레이션 래더)

---

## Gate 3: Implementation Complete

- [ ] ⛔ Gate 0 (Work Dir Pre-flight) 통과했는가?
- [ ] 모든 Step 구현 완료?
- [ ] 빌드 성공? (프로젝트 빌드 검증 통과)
- [ ] 빌드 경고 최소화?
- [ ] 아키텍처 패턴 준수?
- [ ] ⛔ UI · 제스처 · 애니메이션 Step 이 있으면 Step 마다 visual oracle 충족? — 못 본 Step 은 완료가 아니라 미충족으로 보고한다 (F-230 · `modules/build.md` Gate 체크리스트와 같은 기준)
- [ ] ⛔ 아티팩트 기록 완료? (티켓 폴더: 파일, 저장 없이 진행: 건너뜀)
- [ ] ⛔ Step 산출물마다 `## 기각한 위험` 절(위험 행 또는 `없음`)을 남겼는가? (F-523 — 비면 PR 이송 검사가 대조 불가로 멈춘다)
- [ ] ⛔ 새 SPM 패키지 생성이면 Chore 완료? (.gitignore .build 등록, Package.resolved 커밋, pbxproj 등록)
- [ ] 트리거 해당 시 Implication Scan 실행? (modules/lead-reasoning.md + cross-validation.md 참조)
- [ ] 관찰 함의(카테고리 B)가 있으면 사용자에게 보고했는가? · 세션 중 알린 결정('…안으로 정리')을 측정이 뒤집었으면 완료 보고 맨 위에서 정정했는가? (F-638) *[candidate: 1 session evidence]*
- [ ] ⛔ 다른 눈이 봤는가? (8.5 — `/fz-review` 로 바로 이어지면 `눈: fz-review 로 넘김` · 여기서 끝나면 GPT 또는 새 Claude 의 결과와 지적마다의 처분)

---

## Few-shot 예시

```
BAD (마찰 무시):
Step 3 완료. if-else 5개 추가.
→ 분기 폭증 감지 안 함

GOOD:
Step 3 마찰 감지: OrderType 분기 5개 → Strategy 패턴 검토 필요
- 현재: switch orderType { case .delivery: ... case .pickup: ... case .gift: ... }
- 원인: OrderDetailInteractor가 모든 타입을 직접 처리
- 제안: OrderDetailStrategy 프로토콜 + 타입별 구현 분리
- 적고 계속한다: 분리안을 Gate 3 전 보고에 싣는다(공개 표면이 바뀌면 멈추고 묻는다)

BAD (원본 미존재 추가):
// 원본: multipartFormData.append(fileURL, withName: "file")
.init(data: try Data(contentsOf: fileURL), name: "file",
      fileName: "file", mimeType: "application/octet-stream")
→ 원본에 fileName/mimeType 없음. 임의 추가.

GOOD:
.init(data: try Data(contentsOf: fileURL), name: "file")
→ optional 파라미터는 원본에 없으면 생략. 추가 필요 시 AskUserQuestion.
```

```
BAD (빌드 미검증 진행):
Step 2 코드 작성 완료 → 바로 Step 3 착수.
→ 매 Step 빌드 검증 누락. Step 3에서 누적 에러, 원인 Step 격리 불가.

GOOD:
Step 2 완료 → modules/build.md 빌드 검증 → 성공 확인 후 Step 3.
→ clean build가 다음 Step 전제조건. 실패 시 해당 Step에서 격리·수정.
```

## Boundaries

빌드 성공을 확인한 후 다음 Step으로 진행한다.

**Will**:
- 검증된 계획 기반 점진적 코드 구현
- Serena 심볼 도구 활용 정밀 편집
- 프로젝트 빌드 검증
- 빌드 에러 자동 수정

**Will Not**:
- 계획 없이 대규모 코드 생성 (→ /fz-plan)
- 코드 리뷰/검증 (→ /fz-review)
- **팀 공유 영역 자동 변경**: `.swiftlint.yml` / `.github/` / `Package.swift` / `*.xcconfig` / pre-commit hook 등 변경 시 사용자 명시 합의 의무. CLAUDE.md "팀 공유 영역" 정의 우선, 부재 시 fallback list 적용

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| XcodeBuildMCP 실패 | Bash로 xcodebuild 직접 | 수동 빌드 |
| Serena 연결 실패 | Edit + Write 직접 수정 | 수동 편집 |
| 빌드 반복 실패 | 에스컬레이션 래더 (`modules/execution-modes.md`) | 사용자 에스컬레이션 |

## Completion → Next

Gate 3 · 마감(9) 통과 후:
- 8.5 에서 눈을 넘겼으면 `/fz-review "구현한 코드 리뷰해줘"`
- 여기서 이미 봤으면 `/fz-commit` — 같은 diff 를 두 번 보이지 않는다
