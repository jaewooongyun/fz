---
name: fz-fix
description: >-
  버그 수정 + 에러 해결. 빠른 원인 분석과 수정-빌드 사이클.
  예: 고쳐줘, 버그 있어, 크래시 나, 에러 떠, 안 돼 (비사용: 신규 기능 →fz-code, 계획 →fz-plan)
user-invocable: true
argument-hint: "[버그/에러 설명]"
allowed-tools: >-
  mcp__plugin_fz_serena__activate_project,
  mcp__plugin_fz_serena__find_symbol,
  mcp__plugin_fz_serena__get_symbols_overview,
  mcp__plugin_fz_serena__replace_symbol_body,
  mcp__plugin_fz_serena__insert_after_symbol,
  mcp__plugin_fz_serena__find_referencing_symbols,
  mcp__context7__resolve-library-id, mcp__plugin_context7_context7__resolve-library-id,
  mcp__context7__query-docs, mcp__plugin_context7_context7__query-docs,
  mcp__plugin_fz_serena__get_diagnostics_for_file,
  LSP,
  Edit, Read, Bash(xcodebuild *), Bash(cd *), Bash(grep *), Bash(python3 */scripts/*), Bash(*/scripts/gpt-choice.sh*)
metadata:
  provides: [code-changes]
  needs: [none]
  intent-triggers:
    - "수정|고쳐|버그|크래시|에러"
    - "fix|bug|crash|error|patch"
---

# /fz-fix - 버그 수정 스킬

> **행동 원칙**: 빠른 수정-빌드 사이클로 버그를 해결한다. 복잡도가 초과하면 즉시 적절한 스킬로 전환을 제안한다.

## 개요

> 탐색 → 분석 → 수정 → 빌드 (실패 시 반복) → 수정 확인 + 다른 눈

- 빠른 수정-빌드 반복에 최적화
- 수정 확인(Step 4)은 필수다 — 재현 경로에서 확인하고, 만들지 않은 쪽이 한 번 본다(정본 `modules/mode-gate.md`)
- 복잡도 초과 시 자동 전환 제안
- **코드 탐색만 필요한 경우** → `/fz-search` 사용

## 사용 시점

```bash
/fz-fix "API 응답이 null일 때 크래시 발생"     # 버그 수정
/fz-fix "타임아웃을 30초로 변경해줘"            # 간단한 수정
# 코드 탐색이 필요하면 → /fz-search "CheckoutRIB 구조"
```

## 모듈 참조

| 모듈 | 용도 |
|------|------|
| modules/build.md | 빌드 검증 |
| modules/gates.md | 버그 수정 변이 셀 정본 — § 원장 운용 규율 3 (Step 4) |
| modules/execution-modes.md | LOOP 실행 모드 |
| modules/context-artifacts.md | 티켓 폴더 기반 compact recovery + 산출물 전달 |
| modules/plugin-refs.md | Swift 플러그인 참조 (SwiftUI/Concurrency) |
| modules/code-transform-validation.md | 코드 변환 동등성 — 패턴 변환 수정 시 BEC 적용 |
| modules/uncertainty-verification.md | Root-Cause 진단 시 기술적 주장의 Default-Deny 검증 |
| modules/mode-gate.md | 다른 눈 — 누가 몇 번 보는지 · 브리프 · 지적 닫기 (Step 4) |
| skills/fz-gpt/SKILL.md | GPT check 위임 (check verdict contract) |
| modules/gpt-strategy.md | § 단계 실행 판정 — GPT 를 부르기 직전 `gpt-choice.sh decide` 한 줄 |

## 스택 스킬 (있으면 쓴다 · 없어도 진행)

> 상태 줄(선택 도구 상태)의 `스택 스킬` 에 적힌 스킬이 지금 고치는 코드의 언어 · 프레임워크를 다루면, 그 코드를 다루기 전에 Skill 도구로 한 번 부른다. `없음` 이면 건너뛴다(막지 않는다).
> 다른 눈(Step 4)이 새 Claude 면 그 스킬이 요구하는 것 몇 줄을 `스택 스킬 요구 사항` 으로 브리프에 싣는다.
> Swift 파일을 다루는 경우에만 `modules/plugin-refs.md` 를 읽는다(알려진 짝 · 최소 타겟 · 역방향 감지 트리거).

### ⛔ 역방향 트리거 (absence-pattern detection — Swift 파일을 수정하는 경우에만)

> 참조(Swift 파일을 수정하는 경우에만): `modules/plugin-refs.md` "역방향 감지 트리거" 섹션. 동시성 키워드(`@MainActor`, `actor`, `async`)가 부재해도 다음 패턴이 감지되면 안전성 분석을 활성화한다.

수정 대상이 다음 3 패턴 중 하나라도 해당하면 동시성 안전성 검증 의무:

1. **싱글톤 가변 상태**: `static let shared` + 가변 stored property (`var X: T`) — 동기화 메커니즘(`@MainActor` / `actor` / `NSLock` / `OSAllocatedUnfairLock` / serial queue) 부재 시 data race 위험. 수정 시 동기화 추가 또는 actor 전환 검토.

2. **콜백 스레드 모호**: completion handler / `pathUpdateHandler` / delegate callback 내부에 `DispatchQueue.main` / `@MainActor` 보호 부재 — 콜백 실행 스레드 ≠ 소비자 스레드 가능성. context7로 API 콜백 스레드 확인 후 수정.

3. **ObservableObject + @Published + @MainActor 부재**: `@Published var` 쓰기가 background 스레드에서 발생할 수 있는데 클래스/메서드에 `@MainActor` 부재 — UI 스레드 위반 런타임 경고. 수정 시 `@MainActor` 추가 또는 `await MainActor.run` 래핑.

수정 자체가 안티패턴 도입할 위험이 있으므로 fix 시작 전 위 3 패턴 사전 점검 의무.

## 스킬 전환

| Mode/상황 | 전환 | 용도 |
|----------|-----------|------|
| 코드 탐색 필요 | `→ /fz-search` | 전용 탐색 스킬로 전환 |
| 복잡도 초과 | `→ /fz-plan` 또는 `→ /fz-code` | 스킬 전환 |

---

## ⛔ Phase 0: Work Dir Pre-flight

> 참조: `modules/context-artifacts.md` → "Work Dir Resolution" 섹션

**다른 단계보다 먼저 실행한다:**

1. 인자에서 `[A-Z]{2,6}-\d{2,5}` 패턴 추출
2. 패턴 있으면 → `{CWD}/{TICKET}/` 폴더 + index.md 생성 (없으면) + WORK_DIR 설정
3. 패턴 없으면 → 브랜치명 확인 → 없으면 기본 저장 — 날짜 폴더 `{CWD}/NOTASK-{YYYYMMDD}/` 를 선점하고 한 줄로 알린다(같은 날 겹침 · 저장하지 말라는 답 · 쓰기 불가 처리는 정본 `modules/context-artifacts.md` § Work Dir Resolution)

### Gate 0: Work Dir Ready
- [ ] ⛔ 작업 폴더가 정해졌는가? (티켓 · 브랜치 · 기본 저장 날짜 폴더 · 저장 없이 진행 — 정본 § Work Dir Resolution)
- [ ] index.md 존재 확인 완료? (없으면 생성)
- [ ] ⛔ Serena 활성 기록 + `check_evidence_slots.py --profile fix` exit 0? (아래 · WORK_DIR 없는 세션은 건너뜀을 보고)

⛔ **Serena 활성 기록 (F-534 — 첫 단계)**: 순서 · 기록 꼴 · 에러 전파 인용 · 이유는 `modules/tool-status.md` § Serena 활성 기록 — 이 스킬의 검사는 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --profile fix {WORK_DIR}` exit 0 이다(WORK_DIR 이 없는 세션은 건너뛰고 그 사실을 보고한다)
⛔ **선택 도구 상태**: 위 tools.md 첫 줄 끝에 같은 줄로 붙인다(빠지면 검사 exit 1) — 형식 `modules/tool-status.md`(작업 폴더가 없으면 그 모듈의 화면 한 줄)

---

### 티켓 폴더 컨텍스트 로딩 (티켓 폴더(WORK_DIR) 활성 시):
- `{WORK_DIR}/fix/fix-analysis.md` 읽기 → 이전 수정 분석 복원 (있으면)
- `{WORK_DIR}/search/search-result.md` 읽기 → fz-search 탐색 결과 (있으면)

---

### revert/되돌리기 감지

지시에 "되돌리기", "revert", "원상복구", "undo", "롤백" 키워드 감지 시:
→ `cross-validation.md § origin-equivalence` 게이트 활성
→ 키워드 기반이 아닌 **상태 기반**으로 범위 정의 (참조: `modules/lead-reasoning.md`)
→ 완료 후 원본과의 동등성(origin-equivalence) 확인 필수

---

## Mode A: 버그 수정 (Bug Fix)

빠른 수정-빌드 사이클로 버그를 해결한다. 버그의 크기에 따라 방식을 바꾸지 않는다 — 크면 아래 § 스킬 전환대로 넘긴다. 시작할 때 `python3 "${FZ_PLUGIN_ROOT}/scripts/run_metrics.py" start --skill fz-fix --work-dir {WORK_DIR}` 를 부른다(저장 없는 세션은 `--work-dir` 를 뺀다).

> **프로젝트 규칙**: CLAUDE.md `## Code Conventions` 섹션을 따른다.

### Step 1a: Reproduce — 재현 조건 확인

1. **증상 파악**: 에러 메시지, 크래시 로그, 재현 경로 먼저 확인
2. 재현 가능한 정확한 경로를 식별 (UI 흐름, API 호출 순서 등)
3. 화면이 바뀌는 수정이면 고치기 전에 수정 전 사진을 찍는다(`{WORK_DIR}/evidence/`) — 고친 뒤에는 얻을 수 없다. 화면 위 팝업은 닫고, 못 찍으면 '전 화면 없음 — 사유' 를 적는다

### Step 1b: Isolate — 최소 범위로 좁히기

1. **관련 코드 탐색** (Serena):
   - `Grep` → 에러 메시지/키워드 검색
   - `mcp__plugin_fz_serena__find_symbol` → 의심 심볼 찾기
   - `mcp__plugin_fz_serena__find_referencing_symbols` → 호출 관계 파악
2. 원인 후보를 2-3개로 좁힘
3. **회귀면 환경 축도 모은다**: `python3 "${FZ_PLUGIN_ROOT}/scripts/collect_env_axes.py" {정상 ref} {회귀 ref} --repo {GIT_ROOT}` — 컴파일 가드 · 타이머 · 네트워크 · 빌드 설정 · 툴체인 버전 줄 변화가 나온다(F-075 · F-080). ⛔ 후보 목록이다 — 증상 어휘 검색과 따로 보고 판정은 Step 1c 에서 한다. 같은 빌드인데 기기마다 다르면 기기 실행 상태(세션 · 권한 · 네트워크 · 캐시) 축을 OS 축과 함께 연다(F-1246)

### Step 1c: Root-Cause — 증상이 아닌 원인 추적

1. **구조적 추론** (복잡한 버그):
   - 5 Whys — 답마다 근거(로그 · `파일:줄`)를 적는다
   - `/sc:sc-explain` → 프레임워크/라이브러리 깊은 에러의 교육적 설명 (도구 목록에 있으면 쓴다)
2. **⛔ Step 1c 완료 전 코드 수정 금지**. root-cause가 불명확하면 AskUserQuestion.
3. **가설은 관측 전부를 설명할 때 확정한다** — 사용자가 말한 발생 조건과 해소 조건 둘 다(F-749), 증상이 사는 구성 요소의 변형 전체(종류 · 배치 · 기기 · 그리는 주체를 표로 세고 뺀 칸은 '증상 남음/없음' — F-754), 고칠 자리가 앞선 덧대기(보조 뷰 · 분기 · 덮어쓰기)를 넓히는 꼴이면 그 덧대기를 낳은 커밋 본문(덧대기를 없애는 안을 대안 1번으로 — F-753). 이유: 보고된 장면 하나만 설명하는 가설은 그 장면에서 맞고 해소 조건 · 형제 변형 · 뿌리 결정에서 틀린다 — 셋 다 수정 뒤에야 드러났다. 작업 폴더가 있으면 `fix-analysis.md` 에 그 셋(해소 조건 대조 · 변형 표 · 앞선 결정)을 남긴다

### Step 2: 수정

⛔ **패턴 변환 감지** (수정이 비동기/네트워크/UI 패턴 변환을 포함할 때):
- `modules/code-transform-validation.md` 참조. 원본 런타임 특성(스레드, 에러) 확인 후 수정
- Context7로 원본 API 동작 확인. 수정 후 Behavioral Equivalence Check 수행

⛔ **선례 복사** (테스트 대역 · helper 를 같은 축 선례 테스트에서 가져올 때): 선례와의 차이를 열거하고 각 차이가 실제로 읽히는지 확인한다 — 안 읽히면 복사하지 않고 공용 파일로 옮겨 함께 쓴다. `check_moved_code.py {BASE} WORKTREE` 의 `COPY-BLOCK`(새 파일의 추가 줄이 BASE 와 80% 겹침)이 이 자리를 가리킨다 (F-706)

> candidate 신호(활성 아님 · 권장 self-check): 인용한 선례 대조(F-703) · 캐시되는 override getter 의 갱신 경로(F-704) — `references/fix-candidates.md`

| 상황 | 도구 |
|------|------|
| 심볼 수정 | `mcp__plugin_fz_serena__replace_symbol_body` |
| 코드 추가 | `mcp__plugin_fz_serena__insert_after_symbol` |
| 간단 수정 | `Edit` |

### Step 3: 빌드 검증

참조: `modules/build.md` — 빌드 검증 패턴 · 예상 30초 넘는 빌드 · 테스트는 `run_in_background` + 판정 줄 감시가 기본값이고 그동안 입력이 겹치지 않는 다음 일을 한다(같은 모듈 § 긴 실행)

에스컬레이션 래더 적용 (참조: `modules/execution-modes.md` § 에스컬레이션 래더)

### Step 4: Verify Fix (필수)

수정이 재현 경로(Step 1a)에서 문제를 해결했는지 확인:
- `mcp__plugin_fz_serena__find_referencing_symbols` → 참조 무결성 확인
- 화면이 바뀌었으면 수정 후 사진을 수정 전 사진 옆에 둔다
- **변이 셀** (수정 hunk 가 있는 Step 만 — 비용 상한): 수정의 핵심 호출을 지운(되돌린) 사본에서 이 수정을 검증한 같은 테스트 · 검사를 다시 돌려 FAIL 하는지 한 번 잰다 — 통과하면 그 검사는 수정을 보지 않는다(떼어 낸 판정 함수만 부르는 테스트는 본체를 지워도 통과한다). hunk 가 여럿이면 hunk 마다 따로 되돌려 실패하는 검사나 재현 관측 차이가 있는지 보고, 둘 다 없는 hunk 는 커밋에서 빼거나 근거 경로 · 관측 여부를 붙여 사용자 선택지로 올린다(F-702). 수정의 핵심이 식(집합 연산 · 비교 · 경계 · 삼항)이면 그럴듯한 오구현 변이(다른 피연산자 반환 · 연산자 교체)도 1개 이상 돌려 살아남으면 그 변이를 죽이는 케이스를 더한다(F-707). 처방은 fz-code 6.4 와 같다 — 정본 근거 `modules/gates.md` § 원장 운용 규율 3(F-447 · F-705)
- **다른 눈** (정본 `modules/mode-gate.md`): 바로 `/fz-review` 로 이어지면 여기서 부르지 않고 넘겼다고 적는다. 여기서 끝나면 한 번 본다
  - diff 와 눈의 수 · 누가 보는지는 § 몇 명이 보나다. `gpt-choice.sh decide` 가 GPT 를 가리키면 `/fz-gpt check`, 못 쓰면 `[GPT 미사용 — 사유]` 를 적고 새 Claude 코드 눈이다. `eyes` 2 면 구조 눈을 동시에 띄운다
  - 지적은 § 지적 닫기대로 닫는다. 원인을 잘못 짚었다는 지적이면 Step 1c 로 돌아간다. 고친 줄은 § 몇 명이 보나의 재확인 명령으로 잰다
- 작업 폴더가 있으면 원인(Step 1c) · 수정 · 검증 결과와 눈 줄(`눈:` · `- 코드 눈:` · 처분)을 `{WORK_DIR}/fix/fix-analysis.md` 에 적는다 — 다음 세션이 컨텍스트 로딩에서 읽는다 · 저장 없이 진행이면 건너뛴다

---

## 복잡도 판단 및 스킬 전환

### 자동 전환 트리거

| 신호 | 전환 대상 |
|------|----------|
| 3개+ 파일 수정 필요 | `/fz-code` |
| 아키텍처 변경 필요 | `/fz-plan` |
| 새 모듈 생성 | `/fz-plan` → `/fz-code` |
| 코드 탐색/구조 분석 | `/fz-search` |
| 리뷰 검증 원하는 경우 | `/fz-review` |
| 3회 이상 수정 반복 | `/fz-plan` 전환 |
| 빌드 3회 실패 (LOOP 한도) | `gpt-choice.sh decide` 가 `run` · `config` 면 `/fz-gpt check` 보조 진단 1회(`skip` 이면 `[GPT 미사용 — 사유]`) → 결과 보고 → AskUser |

---

## Gate: Bug Fix Complete
- [ ] 작업 폴더가 정해졌는가? (티켓 · 브랜치 · 기본 저장 날짜 폴더 · 저장 없이 진행 — 정본 § Work Dir Resolution)
- [ ] 빌드 성공?
- [ ] 원인-수정 대응 명확?
- [ ] 다른 눈이 봤는가? (Step 4 — GPT 또는 새 Claude 의 결과와 처분 · 바로 `/fz-review` 로 이어지면 넘겼다는 한 줄)
- [ ] 아티팩트 기록 완료? (티켓 폴더: `{WORK_DIR}/fix/fix-analysis.md`, 저장 없이 진행: 건너뜀)

---

## Few-shot 예시

```
BAD (원인 분석 없이 수정):
증상: "탭 전환 시 크래시"
수정: guard let 추가
→ 근본 원인(nil 상태 도달 경로) 미분석. 증상만 숨김.

GOOD (원인 분석 → 수정 → 빌드):
증상: "탭 전환 시 크래시"
Step 1a · 1b: 크래시 로그 분석 → HomeInteractor.didBecomeActive()에서 nil
Step 1c: find_symbol → listener가 detach 후 nil인데 호출됨 → weak var 미적용
Step 2 · 3: weak var + optional chaining 적용 → 빌드 성공
```

```
BAD (복잡 버그에 fz-fix 사용):
"5개 모듈에 걸친 상태 불일치 버그"
→ 영향 범위가 넓어 fz-fix 범위 초과. /fz-search → /fz-plan → /fz-code가 적절.

GOOD (복잡도 초과 시 전환):
Step 1 분석 후 영향 범위 3개 모듈+ → "복잡도 초과. /fz-search로 전환 권장" 보고.
```

```
BAD (GPT 직접 호출):
수정: GPT CLI review 모드(`--uncommitted`) 직접 호출
→ fz-fix allowed-tools에 Bash(codex *) 없음. 권한 에러.

GOOD (/fz-gpt check 위임 패턴):
수정: Step 4 에서 decide 가 run · config 면 /fz-gpt check 위임
→ fz-gpt가 Bash Hygiene/severity 파싱 처리. fz-fix는 verdict 분기만.
```

---

## Boundaries

래더 한도(`modules/execution-modes.md`) 뒤에도 실패하면 근본 원인을 다시 분석하고 사용자에게 알린다. 복잡도 초과 시 즉시 전환한다.

⛔ **Surgical 수정**: 버그 수정은 직접 요청·명백히 필요한 변경만 — 주변 코드를 함께 정리하지 않는다(빠른 수정일수록 drive-by cleanup 위험↑). 범위 외 개선점은 보고만, 실행 금지. [verified: claude-4-best-practices — "A bug fix doesn't need surrounding code cleaned up"]

**Will**:
- 빠른 버그 수정 + 빌드 검증
- 복잡도 초과 시 적절한 스킬 전환 제안
- 만들지 않은 쪽의 확인 1회 (GPT 는 /fz-gpt check 로 위임 · 끈 세션은 새 Claude)

**Will Not**:
- 코드 탐색/구조 분석 (→ /fz-search)
- 새 기능 구현 (→ /fz-plan + /fz-code)
- 대규모 리팩토링 (→ /fz-plan)
- 풀 코드 리뷰 (→ /fz-review)
- GPT CLI 직접 호출 (→ /fz-gpt 위임)
- **팀 공유 영역 자동 변경 (36차)**: fast fix 시에도 `.swiftlint.yml` / `.github/` / `Package.swift` / `*.xcconfig` 등 팀 영역 보호. 사용자 명시 합의 없이 자동 변경 금지

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| Serena 연결 실패 | Grep + Glob 폴백 | 수동 탐색 |
| 빌드 반복 실패 | 에스컬레이션 래더 (`modules/execution-modes.md`) | 사용자 에스컬레이션 |
| 심볼 못 찾음 | 패턴 검색 전환 | Grep 폴백 |
| 복잡도 초과 | /fz-plan 전환 | 사용자 상담 |
| GPT 실패 · 미사용 | `modules/mode-gate.md` § 누가 보나 | 새 Claude 가 본다(Step 4) |

## Completion → Next

- 버그 수정 완료: 사용자에게 보고 + 테스트 방법 안내(보고 직전 `run_metrics.py end --skill fz-fix --work-dir {WORK_DIR} --status completed`)
- 복잡한 수정: `/fz-review` 제안
- 탐색 필요: `/fz-search` 제안
- 탐색 후 변경 필요: `/fz-plan` 또는 `/fz-code` 제안
