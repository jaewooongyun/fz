# Peer Review Verification Gates

Synthesize 단계에서 실행하는 검증 게이트.
4.4 → 4.4-A → 4.5 → 4.6 → 4.6.5 → 4.7 → **4.7-S** → 4.7-A (+ Origin Verification) → 4.8 → 4.9 → 4.10 순서로 적용. 게이트 통과 후 CHECKPOINT 저장.

## 목차

- [Module Role (UC-12, v4.7.1)](#module-role-uc-12-v471)
- [Gate 4.4: Factual Claim Verification (Major+ 이슈)](#gate-44-factual-claim-verification-major-이슈)
- [Gate 4.4-A: Mapping Fidelity Gate (refactoring PR, v4.4.0)](#gate-44-a-mapping-fidelity-gate-refactoring-pr-v440)
- [Gate 4.5: Line Verification (리포트 Major 이상 · 게시 코멘트 전건)](#gate-45-line-verification-리포트-major-이상--게시-코멘트-전건)
- [Gate 4.6: Compiler-Verifiable Claim Gate](#gate-46-compiler-verifiable-claim-gate)
- [Gate 4.6.5: Inheritance Chain Impact Gate](#gate-465-inheritance-chain-impact-gate)
- [Gate 4.7: Behavior-Verifiable Claim Gate](#gate-47-behavior-verifiable-claim-gate)
- [⛔ 4.7-S: 증상 관측 지점 (F-285 — 6건 전부 철회)](#-47-s-증상-관측-지점-f-285--6건-전부-철회)
- [Gate 4.7-A: Deleted Logic Migration Check](#gate-47-a-deleted-logic-migration-check)
- [Gate 4.8: Reactive Error Path Gate (RxSwift/Combine)](#gate-48-reactive-error-path-gate-rxswiftcombine)
- [Gate 4.9: Call-site & Convention Verification](#gate-49-call-site--convention-verification)
- [Gate 4.10: Implication Falsification (Major+ 이슈)](#gate-410-implication-falsification-major-이슈)
- [Session-added Assets Application (Checkpoint 직전)](#session-added-assets-application-checkpoint-직전)
- [Checkpoint (Gates 완료 후)](#checkpoint-gates-완료-후)

---

## Module Role (UC-12, v4.7.1)

- **Role**: **Consumer** (evidence 기반 gate 운영)
- **Consumes**: `modules/evidence-collection.md` raw evidence rows (Gate 4.4-A, 4.7-A에서 evidence 파일 소비)
- **Direction**: producer ← consumer
- **Note**: a2 절차에서 evidence-collection을 참조하는 것은 procedure cross-reference (dependency edge 아님). 합병 ❌ (Progressive Disclosure 보호).

> Gate 4.4 (Factual Claim Verification)는 PR에서 발견된 3건의 오탐을 방지하기 위해 추가.
> 에이전트의 사실적 주장(existence/source/behavior/origin)을 Orchestrator가 기계적으로 검증한다.
> Gate 4.4-A (Mapping Fidelity Gate, v4.4.0)는 Mapping Layer SPOF 방어. evidence 매핑이 ground truth와 atom-level 동등인지 검증한다.

---

## Gate 4.4: Factual Claim Verification (Major+ 이슈)

> **핵심 원칙**: 에이전트의 "파일 X에 심볼 Y가 있다/없다" 주장은 empirical fact이다.
> Orchestrator가 git grep/git show로 기계적으로 확인한다. 에이전트 합의(3/3)는 사실을 보장하지 않는다.
>
> PR 교훈 3건:
> - Sonnet "ReceiptPrinterManager.swift (L65)에서 LegacyAlertView 호출" 주장 → git grep 결과 0건 (환각)
> - 2/3 모델 "서버 제공 타이틀 무시" 주장 → throw site 확인 시 클라이언트 하드코딩 (부분 코드 읽기)
> - 3/3 모델 "새로운 continuation hang 위험" 주장 → base 코드에도 동일 패턴 (origin 오판)

**대상**: INCLUDE 이슈 중 severity **Major 이상** 전체. Minor는 선택적.

**처리 절차**:
```
1. 이슈의 핵심 주장(claim) 추출 + 유형 분류:

   | 주장 유형 | 예시 | 검증 방법 |
   |----------|------|----------|
   | Existence | "파일 X에 심볼 Y가 잔존" | git --literal-pathspecs grep -nF -e '{Y}' pr-{PR} -- '{X}' |
   | Source | "이 값이 서버에서 온다" | git show pr-{PR}:{file} → 값 생성 site 확인 |
   | Behavior | "새 코드에서 W 동작이 누락" | git show pr-{PR}:{file} + base:{file} → 비교 |
   | Origin | "이것은 regression이다" | git show base:{file} → old 코드에 동일 패턴? |

2. 주장 유형별 기계적 검증 (Orchestrator가 Bash로 직접 실행):

   Existence Claim:
     주장이 파일을 들었으면 먼저 git cat-file -e 'pr-{PR}:{파일}' — 없으면 git diff -M --name-status "$(cat {WORK_DIR}/base-sha.txt)" pr-{PR} 에서 그 경로의 줄을 찾는다. `R` 줄이면 개명이라 새 경로로 잇고, `D` 줄이면 지워진 파일이다: 주장 반증 → EXCLUDE. 줄이 없으면 PR 이 만진 파일이 아니라 경로를 잘못 읽은 것이라 판정하지 않는다(이름이 같은 다른 자리의 파일로 잇지 않는다)
     git --literal-pathspecs grep -nF -e '{symbol}' pr-{PR} -- '{주장이 든 파일}' (따옴표와 `--literal-pathspecs` 가 `[id].tsx` 같은 이름을 셸과 git 의 글롭에서 지킨다 · 확장자로 거르지 않는다 · 주장이 파일을 들지 않으면 `--` 뒤를 뺀다)
     → 1건+: 걸린 줄이 주장한 선언 · 사용인지 읽는다. 맞으면 주장 확인 → INCLUDE 유지. 주석 · 문서 · 이름이 같은 다른 것뿐이면 0건과 같다
     → 0건: 그 파일에 확실히 있는 낱말을 같은 명령으로 한 번 찾는다. 그것도 0건이면 명령이 틀린 것이라 판정하지 않는다. 잡히면 주장 반증 → EXCLUDE

   Source Claim:
     git show pr-{PR}:{file} | grep -A5 '{context}'
     → evidence/producer-consumer.md와 대조
     → 불일치: 주장 반증 → EXCLUDE

   Behavior Claim:
     git show base:{file} vs git show pr-{PR}:{file}
     → evidence/old-new-pairs.md와 대조
     → 동일 동작: 주장 반증 → severity 하향 or EXCLUDE

   Origin Claim (regression 주장):
     git show base:{file} | grep '{pattern}'
     → base에도 동일 패턴 존재: origin을 pre-existing으로 재분류
     → severity cap: suggestion

3. 검증 결과 기록:
   ├─ 주장 확인 → INCLUDE 유지, claim_verified: true
   ├─ 주장 반증 → EXCLUDE, claim_verified: false, reason: {증거}
   └─ 검증 불가 → confidence ceiling 65 + [검증 필요] 태그
```

**비용**: Major 이슈당 ~10초 (git grep/show 1-2회). 전체 리뷰에 30-60초 추가.

---

## Gate 4.4-A: Mapping Fidelity Gate (refactoring PR, v4.4.0)

> **핵심 원칙**: refactoring PR의 API/condition mapping이 ground truth와 atom-level 동등인지 검증한다.
> Mapping Layer SPOF 방어 — 6-Layer LLM 검증이 같은 evidence 매핑 base를 공유하면 매핑 오류는 layer 수와 무관하게 통과한다.
>
> PR 교훈 `[미검증: 사용자 제공]`:
> - `ReachabilityManager.isReachableViaWWAN() = (Reachable AND IsWWAN)` 이중 게이트
> - evidence 매핑이 `→ isReachableViaCellular`로 simplify되어 reachable 게이트 누락
> - 6-Layer 검증 (boolean equiv + Opus + Sonnet + GPT + Lead self + DA) 모두 통과 → CodeRabbit (rule-based) 단독 발견

### Pre-Trigger (fail-closed)

**조건**: refactoring PR 감지 시 (diff에 API rename, 패턴 변환, type substitution 1건+)

**Action**:
1. `${WORK_DIR}/evidence/semantic-mapping.md` 존재 확인
2. **부재** → ❌ Critical 이슈 자동 생성 ("Mapping artifact missing for refactoring PR")
3. **존재** + row 0건 → ⚠️ Major 이슈 ("Refactoring PR with empty mapping")
4. **존재** + row 1+ → 기본 Gate 4.4-A 발동

→ Mapping artifact 자체 누락 시 SPOF 재발 가능성 차단.

### 절차

1. `semantic-mapping.md`의 모든 mapping row 추출
2. 각 row 검증:
   - `mapping_status=verified` → 통과
   - `mapping_status=lossy` → ❌ candidate issue 자동 승격 (agent 투표와 무관)
   - `mapping_status=unverified` + agent가 "동등/OK/문제없음" 결론 → ⚠️ confidence ceiling 65 + `[mapping 검증 필요]` 태그
   - `mapping_status=over-mapped` → ⚠️ Major 이슈 (intentional? 사용자 확인)
3. 3/3 agent 동의여도 Basis가 `IO`이고 mapping evidence가 unverified → ❌ INCLUDE 금지 (기존 Basis CV/IO 구조 재사용)

### Failure 시 동작

- `lossy` → Critical 이슈로 보고. Synthesize 단계에서 자동 INCLUDE.
- `unverified` + 동등 결론 → confidence ceiling + 사용자 검토 요청.
- `over-mapped` → Major 이슈 (사용자 확인).

### 효과

"모든 LLM이 같은 mapping을 믿고 OK"인 경우에도 deterministic evidence (`mapping_status=lossy`)가 우선 → Synthesize 단계에서 이슈 자동 생성. Layer Diversity 본 게이트 안에서 통합 해결 (deterministic source + LLM 판단).

**비용**: mapping row당 ~10초 (git show + atom 비교). 전체 리뷰에 N×10초 추가.

**참조**: `modules/evidence-collection.md` a2 절차, `modules/uncertainty-verification.md` Default-Deny mapping claim, `agents/review-quality.md` §7 Source Fidelity (mapping atom 검증).

---

## Gate 4.5: Line Verification (리포트 Major 이상 · 게시 코멘트 전건)

트리거는 severity 가 아니라 **게시 대상 여부**다(F-069): (a) 리포트만 → Major 이상 (b) `--post`(payload 를 만든다) → 게시하는 comments[] **전건**(minor · suggestion 포함).
⛔ 앵커 계산의 입력 줄은 이 게이트를 통과한 값이어야 한다 — `diff_anchors.py` 는 줄이 hunk 안인지만 보고 **맞는 줄인지**는 보지 않는다(엉뚱한 줄도 hunk 안이면 anchorable).
렌더 경로는 site 마다 `expect`(그 줄에 있어야 할 코드 조각)를 적는다 — `render_review.py` 가 payload 를 만들 때 앵커 구간의 diff 줄과 대조해 없거나 어긋나면 거부한다.

Major 이상 이슈의 line_range를 실제 PR 브랜치 코드로 검증:
1. `git show pr-{PR_NUMBER}:{FILE}` 로 실제 코드 확인
2. 에이전트가 보고한 line_range와 실제 위치 대조
3. 불일치 시 실제 라인 번호로 업데이트 → `verified_line_range` 필드 추가
4. evidence_trace의 코드 블록에 `file:line` 주석 보강

---

## Gate 4.6: Compiler-Verifiable Claim Gate

> **핵심 원칙**: "컴파일러 경고/에러가 발생한다/않는다"는 에이전트가 추론할 수 없는 empirical fact. 컴파일러가 final judge.
>
> 사례 교훈: 3/3 에이전트 "UITabBarItem Sendable 경고 발생" 주장 → 실제: 경고 없음, 제안 코드(@MainActor 추가) 오히려 경고 발생. Swift 5.10 sending semantics를 아무도 컴파일러로 확인하지 않았음.

**4.6 gate 실행 전**: 현재 Synthesize 중간 상태를 `synthesized-issues-partial.json`으로 저장할 것.

**감지 조건** (하나라도 해당하면):
- perspective: `concurrency` 또는 `sendable`
- 설명에 `경고`, `warning`, `Sendable`, `sending`, `actor isolation`, `@MainActor` 포함
- 클레임이 "이 코드가 컴파일러 경고를 발생시킨다/않는다"

**처리 절차**:
```
1. INCLUDE 이슈 중 Compiler-Verifiable 이슈 식별
2. xcrun --sdk iphonesimulator swiftc -emit-sil -o /dev/null -strict-concurrency=complete -swift-version 5 -target arm64-apple-ios{최소 버전}-simulator minimal_repro.swift 실행
   - minimal_repro: git show pr-{PR}:{FILE}에서 해당 함수/클로저 추출
   - 화면 프레임워크를 쓰지 않는 조각은 xcrun swiftc -emit-sil … 로 충분하다(--sdk · -target 만 뺀 같은 인자)
   - 주장한 진단이 나오지 않았는데 조각 자체가 컴파일되지 않는 오류(no such module · 심볼 없음 · 타입 오류)나 주장과 다른 error 가 하나라도 있으면 '경고 없음' 이 아니라 검증 불가로 둔다 — 컴파일러가 앞 단계에서 멈춰 뒤 단계의 경고를 내지 않는다 · -typecheck 는 sending 경고를 내지 않는다
   - 주장한 진단이 나왔어도 같은 모드에서 조각 자체의 오류(위와 같은 것)가 함께 있으면, 그 오류가 진단에 나온 타입 · 격리 · 호출과 무관하다는 것을 확인한 뒤에만 센다 — 확인하지 못하면 빠진 선언을 채워 다시 컴파일하거나 검증 불가로 둔다
   - 주장한 동시성 진단이 error 로 나왔으면 아래의 경고가 나온 것으로 센다 — Swift 6 모드는 같은 진단을 error 로 내고, 격리 위반은 Swift 5 모드에서도 대개 error 다. 판정은 언어 모드마다 따로 하고, 한 모드에서 주장한 진단이 나왔으면 다른 모드의 무관한 error 로 뒤집지 않는다
3. 결과 해석:
   ├─ "경고 발생한다" 주장 + 실제 경고 없음 → EXCLUDE (이슈 DROP)
   ├─ "경고 발생한다" 주장 + 실제 경고 있음 → INCLUDE 유지
   └─ Swift 6 모드도 추가 확인: -swift-version 6
4. synthesized-issues.json 의 그 이슈에 기록: compiler_verified: true/false + result
```

**검증 불가 시** (XcodeBuildMCP 없음, SDK 미확인 등):
- confidence ceiling → 65
- 이슈에 `[컴파일러 검증 필요]` 태그 추가

---

## Gate 4.6.5: Inheritance Chain Impact Gate

> PR 교훈: Base class init에 optional DI 파라미터 추가 시, 3/3 Claude 에이전트가 미탐지. GPT(gpt-5.4)만 발견.
> 원인: diff에 subclass init 변경이 없어 분석 대상에서 제외됨. 컴파일러도 default value 존재로 미탐지.

**감지 조건** (하나라도):
- diff 에 class init · willSet/didSet 변경
- INCLUDE 이슈 중 "DI 변경", "init 시그니처", "optional", "willSet/didSet" 키워드

⛔ **하위 클래스 근거가 없다고 조용히 스킵하지 않는다.** 입력은 `evidence/caller-analysis.md` `## 구현` 의 하위 클래스 목록이다(깊은 실행은 상시 · 기본은 init·DI·초기화 경로 · class init · willSet/didSet 변경 시 — `modules/peer-review-tiers.md` § 근거 표의 `caller-analysis` 행). 목록이 없으면 Lead 가 `git grep` 으로 즉석 수집한다. 그래도 못 하면 이 게이트와 **관점 6(Dependency Impact) 전체**가 부분 수행이다 — 리포트에 **"관점 6·Gate 4.6.5 부분 수행 — 하위 클래스 근거 없음"**을 명시하고 confidence ceiling 70을 적용한다.

**처리 절차**:
```
1. caller-analysis.md `## 구현` 의 하위 클래스 목록에서 변경된 base class 추출
2. 각 subclass init 패턴 검증:
   ├─ super.init(newParam: value) 명시 전달 → OK
   └─ default init (newParam = nil) → Step 3으로
3. 화면 기능 교차 검증:
   ├─ subclass가 사용되는 View 파일 Read
   ├─ 해당 dependency를 활성 사용하는 UI 컴포넌트 존재? (coupon, checkout, network 등)
   └─ 존재 → severity major (silent regression)
4. 결과:
   ├─ 모든 subclass 확인 + 필요한 곳 주입됨 → confidence 유지
   ├─ 미주입 + 화면에서 dependency 미사용 → 안전 (기록만)
   └─ 미주입 + 화면에서 dependency 활성 사용 → INCLUDE severity major
```

**Functional Test**:
- Given: Base init에 optional param 추가, subclass 여러 개 → When: Gate 실행 → Then: 미주입+활성 화면 major 보고
- Given: Base init 변경 없음 → When: 조건 체크 → Then: Gate 스킵
- Given: 하위 클래스 목록 없음 → When: Gate 실행 → Then: Lead 가 `git grep` 으로 즉석 수집해 진행 (ceiling 없음)
- Given: 하위 클래스 근거를 수집하지 못함 → When: Gate 실행 → Then: "관점 6·Gate 4.6.5 부분 수행" 명시 + confidence ceiling 70

---

## Gate 4.7: Behavior-Verifiable Claim Gate

> **핵심 원칙**: "이 상태가 런타임에 실제로 발생할 수 있다"는 에이전트가 패턴으로 추론할 수 없는 empirical fact. 상태 할당 경로를 추적해야 한다.
>
> 사례 교훈: 3/3 에이전트가 `isCouponApplicable` guard 누락을 major로 판정(confidence 90). 실제: `isAtMinimumTotal = false`는 `applyCoupon()` 안에서만 할당되고, 모든 `applyCoupon()` 호출부는 이미 가드를 갖고 있음 → 불변식 성립 → false positive. 3/3 동의가 false confidence를 증폭.

**감지 조건** (하나라도 해당하면):
- 이슈 유형: "missing guard condition"
- 이슈 유형: "기존 패턴 X가 있는데 새 코드에 없음" (Pattern-Consistency)
- 설명에 `guard 누락`, `조건 없음`, `발생할 수 있다`, `될 수 있다` 포함
- perspective: `architecture`, `state-management`, `guard`

**처리 절차**:
```
1. INCLUDE 이슈 중 Behavior-Verifiable 이슈 식별
2. 핵심 상태 변수(guarded variable) 식별
3. 해당 변수의 ALL assignment 위치를 Grep으로 "{variable} = " 검색
4. 각 setter에서 논쟁 중인 guard가 이미 상위에서 적용되는지 확인
5. 결과 해석:
   ├─ 모든 setter가 이미 guard에 의해 보호됨 → 불변식 성립
   │   → confidence ceiling 65 + "[불변식 확인 필요]" 태그 + severity 하향 검토
   ├─ guard 없는 setter 경로 존재 → 불변식 불성립 → INCLUDE 유지
   └─ 추적 불가 → confidence ceiling 70 + "[런타임 검증 필요]" 태그
6. synthesized-issues.json 의 그 이슈에 기록: behavior_verified: true/false + trace
```

⛔ **'이 상태에 갇힌다' 류 주장**은 탈출 경로를 다 세는 것으로 끝나지 않는다 — 그 상태로 들어가는 진입 함수의 **프로덕션 호출자**만 센다(테스트 · 선언 · 주석 제외). 그리고 그 호출부의 가드까지 확인한다(F-243: 프로덕션 호출은 1건뿐이었고 그 호출부가 이미 막고 있었다). 탈출 · 갱신 경로가 **없다**는 판정도 같다 — 경로 위의 간접 호출(이름이 화면만 다시 그리는 것처럼 보이는 `reload()` 류)을 이름으로 추정하지 않고, 말단 구현까지 Read 한 파일:줄을 적는다(F-086).

### ⛔ 4.7-S: 증상 관측 지점 (F-285 — 6건 전부 철회)

위 절차는 **배선**만 본다 — setter 를 전수로 찾고 guard 를 확인한다. 그런데 배선이 전부
사실이어도 발견이 틀릴 수 있다. **그 값을 그리는 뷰가 그 시점에 계층에 없으면** 사용자는
아무것도 보지 못한다.

실측: `major`·`regression` 6건이 배선 4단계를 전부 확정하고도 전부 철회됐다. 가장 선명한 건
`cartLineItems` → `orderSubtotal` → `CheckoutBar.totalLabel` 까지 다 맞았는데,
그 상태로 가는 호출부가 거의 다 다른 화면으로 덮고 장바구니 바는 그 라벨을 아예 그리지 않았다.

**`severity` 가 `minor` 이상인 INCLUDE 이슈는 두 칸을 채운다.**

| 필드 | 묻는 것 | ⛔ 답이 아닌 것 |
|---|---|---|
| `symptom_screen` | 그 증상이 보이는 구체 화면·뷰 이름 | "A→B→C 로 값이 흐른다" (배선) |
| `symptom_reach` | 그 화면이 그 상태로 떠 있게 되는 사용자 동작 — 근거는 그 화면 listener 프로토콜 전수 확인 또는 `grep <진입> -- <그 화면 디렉토리>` 결과 (F-262) | "이론상 가능하다" · 공용 라우터에 그 메서드가 있다 |

```
채움 → INCLUDE 유지
빈칸 → suggestion 으로 강등 (severity 를 지우지 말고 강등 사유를 남긴다)
```

⛔ **비용이 근거다.** S6 을 죽인 질문("그 라벨이 뜨는 화면이 있나")에 든 비용은 **grep 두 번**이었다.
배선 4단계를 따라간 비용보다 싸다.

기계 판정 — `synthesized-issues.json` 에서:

```bash
jq -r '.issues[]
  | select(.severity_final=="major" or .severity_final=="minor")
  | select((.symptom_screen // "") == "" or (.symptom_reach // "") == "")
  | .id' synthesized-issues.json
```

출력이 비어야 통과. 한 건이라도 나오면 그 id 를 `suggestion` 으로 내리거나 두 칸을 채운다.
⛔ 도달 근거가 틀린 것을 발견하면 그 이슈에서 파생된 산출물(리포트 · 코멘트 · 확인 안내)을 **전부** 고친다 — 한 파일만 고치면 나머지가 틀린 경로를 계속 말한다(F-262).
⛔ 배선 추적 기록(`evidence_trace`)이 채워져 있다는 것은 이 게이트의 통과 근거가 **아니다** —
6건 모두 `evidence_trace` 가 충실했다.

> 인접 교훈(정적 게이트는 실행을 대신하지 못한다)은 같은 교훈이나 **제스처·UI 구현**
> 맥락으로 좁게 적혀 있어 리뷰 severity 판정에 연결되지 않았다. 이 게이트가 그 연결이다.

#### 같은 질문을 **방어**에도 한다 (F-291)

증상에 도달 경로를 요구하는 이유가 방어에도 그대로 적용된다. 이슈가 *"여기에 검사가 있다"* 를
근거로 severity 를 내리거나 올릴 때, 그 검사가 **실제로 차단하는 경로에 있는지**를 묻는다.

판정기가 둘 이상이면 어느 것이 차단하는지 먼저 지목한다.

| 묻는 것 | ⛔ 답이 아닌 것 |
|---|---|
| 이 방어가 놓인 경로가 실패를 **막는** 경로인가 | "코드에 존재한다" (grep) |
| 판정기가 여럿이면 **차단하는** 쪽이 이것을 보는가 | "다른 판정기가 본다" |

실측 근거: 게이트 원장을 재검증하는 경로는 도구 부재를 관측하는데, 세션을 실제로 차단하는
경로는 원장을 파싱만 해서 같은 순간에 `ALL MET` 을 읽었다. 방어는 존재했고 발화하지 않았다.

---

Pattern-Consistency 이슈: 패턴 불일치가 functional difference를 만드는지 확인. 아니라면 confidence ceiling 75.

---

## Gate 4.7-A: Deleted Logic Migration Check

> **핵심 원칙**: "diff에서 코드 삭제 = 로직 누락"이라고 단정할 수 없다. 모듈화/리팩토링 PR에서는 로직이 다른 파일로 이동하는 것이 일반적이다. 삭제를 발견하면 "PR 전체에서 동일 로직이 다른 위치로 이동했는지"를 먼저 확인해야 한다.
>
> 사례 교훈: review-quality가 Interactor의 `guard trackingState() != .open` 삭제를 "연결 상태 체크 누락 (minor regression)"으로 판정. 실제: guard가 `CourierTrackingUseCase.connect()` 내부로 이동한 것. diff는 파일 A의 `-guard`와 파일 B의 `+guard`를 별개 이벤트로 보여주므로 이동을 자동 연결하지 않는다.

**감지 조건** (하나라도 해당하면):
- origin이 `regression`이고 설명에 `삭제`, `누락`, `제거`, `없음`, `빠짐`, `removed`, `missing`, `deleted` 포함
- "기존에 있던 X가 새 코드에 없다" 유형의 이슈
- PR이 모듈화/리팩토링 목적 (레이어 간 코드 이동이 빈번한 컨텍스트)

**처리 절차**:
```
1. INCLUDE 이슈 중 "삭제/누락" 키워드가 포함된 regression 이슈 식별
2. 삭제된 로직의 핵심 패턴 추출 (함수명, guard 조건식, 핵심 키워드)
3. PR 브랜치 전체에서 해당 패턴을 Grep 검색:
   - `git show pr-{PR}:{FILE}` 로 변경 파일 직접 확인
   - 또는 Grep으로 PR에서 변경된 파일 전체 스캔
4. 결과 해석:
   ├─ 동일/유사 로직이 다른 파일에 존재 → "relocated" 판정
   │   → EXCLUDE (이슈 DROP) — synthesized-issues.json 에 disposition exclude + disposition_reason relocated
   ├─ 유사하지만 조건/범위가 다름 → confidence ceiling 70 + "[이동 확인 필요]" 태그
   └─ 어디에도 없음 → INCLUDE 유지 (진짜 삭제)
```

**Few-shot 예시**:
```swift
// BAD: diff에서 삭제만 보고 즉단
// Interactor diff: -guard CourierSDK.trackingState() != .open else { return }
// → "연결 상태 체크 누락 (regression)" 판정
// (UseCase에 이동한 것을 확인하지 않음)

// GOOD: 삭제 발견 → PR 전체에서 핵심 패턴 검색
// 1. 삭제된 패턴: "trackingState() != .open"
// 2. Grep 검색: git show pr-{PR} 전체에서 "trackingState" 검색
// 3. 발견: CourierTrackingUseCase.swift:57에 동일 guard
// 4. 판정: relocated → 이슈 DROP
```

### Gate 4.7-A 확장: Origin Verification (모든 regression 이슈)

> PR 교훈: 3/3 모델이 "새로운 continuation hang 위험" → regression 판정(confidence 88).
> 실제: base 코드의 `LegacyAlertView.instantiateAlert()` guard에서도 동일한 continuation leak 패턴 존재.
> base 코드와 비교하지 않고 새 코드만 분석하면 pre-existing 패턴을 regression으로 오판한다.

**대상**: 기존 4.7-A 대상(삭제/누락) + **모든 regression 판정 이슈**

**추가 절차** (기존 4.7-A 이후):
```
모든 origin: regression 이슈에 대해:
1. evidence/base-patterns.md에서 해당 코드 패턴의 base 버전 확인
2. evidence/old-new-pairs.md에서 old/new 코드 비교
3. base에 동일/유사 취약점 패턴이 존재하면:
   ├─ 동일 패턴 (코드 구조 같음) → origin: pre-existing, severity cap: suggestion
   ├─ 유사 패턴 (다른 메커니즘 같은 효과) → origin 유지, "[base에도 유사 패턴]" 태그
   └─ base에 없는 새 패턴 → origin: regression 확인 (severity 유지)
4. 그 이슈의 base_evidence 칸에 기록: path:line@base-sha (아래 기계 검사의 review.json 칸과 같은 형식)

⛔ evidence 파일이 없으면 (Gather에서 미수집):
  Orchestrator가 즉석에서 git show base:{file} 실행하여 확인.
  "확인 불가" 상태로 INCLUDE하지 않는다.
```

**기계 검사 (큐레이션 경로 — F-037)**: Curate 결과 review.json 의 `origin: regression` 이슈는 `evidence`(@head)와 별도로 `base_evidence`(`path:line@sha`)를 둔다. 기준은 **`meta.base_sha` = `base-sha.txt`** 다 — gather.sh 가 base/ 를 실제로 떠 온 커밋(PR · 브랜치 · `--base` 세 경로 공통 · review.json 폴더의 target.json 과 같은 자리)이다. `scripts/check_comment_worthy.py` 와 `scripts/render_review.py`(렌더 전 같은 검사)가 base_evidence @sha · meta.base_sha 를 이 파일과 대조한다 — 파일이 없으면 판정 불가(exit 2), head sha · 낡은 로컬 develop sha 근거는 위반이다. 강점은 `strengths` string[] 그대로 두고 원소마다 `strengthGaps[{claim, uncovered}]`(그 강점이 못 막는 시나리오)를 둔다(F-117 · F-517). ⛔ 이 검사는 `excluded` 키가 있는 큐레이션 리뷰에만 돈다 — 비큐레이션 경로(`--no-curate`)에는 적용되지 않으므로 위 절차를 손으로 지킨다.

---

## Gate 4.8: Reactive Error Path Gate (RxSwift/Combine)

> **핵심 원칙**: "Observable/Single이 에러를 emit한다"는 에이전트가 시그니처만으로 추론할 수 없다. 에러 경로를 추적해야 한다.
>
> 사례 교훈: 3/3 에이전트가 "flatMapLatest onError 누락 → 스트림 영구 종료" 주장(confidence 88). 실제: `updateCartBadge`가 `async`(non-throws)이고 내부 모든 에러를 `try?`로 흡수 → Single은 error emit 불가 → false positive.

**감지 조건** (하나라도 해당하면):
- perspective: `rx-error-propagation`, `stream-lifecycle`
- 설명에 `subscribe onError 누락`, `스트림 종료`, `에러 전파`, `onError 핸들러` 포함
- 에이전트가 "에러 시 스트림이 종료된다"고 주장

**처리 절차**:
```
1. INCLUDE 이슈 중 Reactive Error Path 이슈 식별
2. 문제 Observable/Single의 실제 에러 emit 가능성 확인:
   a. 소스 함수 시그니처 — `async throws` 여부 확인
      └─ throws 없으면 Single<Void>는 error emit 불가 → EXCLUDE
   b. 내부 `try?` / `.catch` / `.catchErrorJustReturn` 등 에러 흡수 여부 검색
   c. Kingfisher/URLSession 콜백에서 에러가 실제로 Single error로 전달되는지 확인
3. 결과 해석:
   ├─ 에러 emit 불가로 확인 → EXCLUDE — synthesized-issues.json 에 disposition exclude + disposition_reason(에러 emit 불가)
   └─ 에러 emit 가능 → INCLUDE 유지, evidence_trace에 에러 경로 명시
```

**Library 시맨틱 참고**:
- `Single.create { callback in callback(.success(...)) }` 안의 async closure가 `async`(non-throws)면 error emit 불가
- Kingfisher 8 `retrieveImage` 자체는 throws이지만, 호출부에서 `try?`로 감싸면 Single에게 에러 전달 안 됨
- RxSwift `flatMapLatest` + `subscribe()` (onError 없음): 업스트림이 error emit 불가면 안전

---

## Gate 4.9: Call-site & Convention Verification

> 사례 교훈: 3/3 모델이 "UseCase default param이 DIP 위반"을 major로 판정.
> 실제: (1) AppComponent가 이미 같은 패턴 사용 (convention), (2) default 없는 UseCase의
> caller(ViewModel)가 오히려 더 많은 concrete 타입을 참조 (역방향 문제).
> 선언부 분석만으로는 실제 영향을 알 수 없다.

**대상**: INCLUDE 이슈 중 init/DI/API 설계 관련 전체 + `evidence-convention.md` 의 행 전부(INCLUDE 이슈 유무와 무관 — F-516)

**처리 절차**:
```
1. evidence/caller-analysis.md에서 해당 이슈의 caller 코드 확인:
   ├─ 이슈가 "X를 수정하라"고 제안 → 수정 후 caller가 더 많은 타입을 알아야 함?
   │   YES → 역효과 (confidence -30 + "[caller 역효과]" 태그)
   │   NO → 통과
   └─ caller 데이터 없음 → Orchestrator가 즉석 수집 후 판단

2. evidence/convention-samples.md에서 동일 패턴 확인:
   ├─ Convention (3+ 모듈) → severity cap: suggestion + "[프로젝트 convention]"
   ├─ Minority (1-2 모듈) → confidence 유지
   ├─ Novel (0 모듈) → confidence 유지
   └─ [관례 이탈] 이번 변경만 형제 관례와 다르다(evidence-convention.md 의 '형제가 모두 가진 guard 조건 없음' ·
      convention-samples 다수 형태의 반대) → **발견 근거로 쓴다** — 빠진 조건이 동작을 바꾸면 bug, 의도를 모르면
      intent-question. measure 에 형제 N:M 을 적는다. ⛔ 관례는 지적을 깎는 데만 쓰지 않는다(F-516 · F-115 S2) · 같은 주어를 판정하는 조건식이 형제 다수보다 넓거나 좁아진 분기도 관례 이탈이다(F-516)

3. 복합 판정:
   ├─ caller 역효과 + convention → EXCLUDE (이슈 DROP)
   ├─ caller 역효과만 → confidence -30
   ├─ convention만 → severity cap: suggestion
   └─ 둘 다 아님 → INCLUDE 유지
```

**Few-shot**:
```
BAD (Gate 4.9 미적용):
  "UseCase default param 제거하라" (major) → 그대로 리포트에 포함
  실제: 프로젝트 convention + 제거 시 caller(ViewModel)가 Repository까지 참조

GOOD (Gate 4.9 적용):
  Step 1: caller-analysis → ViewModel이 full chain 참조 발견 → 역효과
  Step 2: convention-samples → AppComponent, Builder 3곳에 동일 패턴 → Convention
  결과: EXCLUDE (caller 역효과 + convention)
  대안 발견: "오히려 누락된 UseCase에 default 추가" (caller 개선 방향)
```

---

## Gate 4.10: Implication Falsification (Major+ 이슈)

> F-067 — 렌즈 발견의 **사실**은 4.4~4.9 가 재지만, 그 발견이 무엇을 뜻하는지(`impact` 문장)에는 게이트가 없었다. 사실이 맞아도 함의가 틀리면 major 가 된다.

`severity` 가 `major` 이상인 이슈마다 `impact` 문장의 **부정형을 한 번 시도**한다.

| impact 형태 | 반증 질문 | 실측 |
|---|---|---|
| "리뷰어 · 팀이 인지하지 못한다" | 인지 경로가 정말 없나 | diff 의 테스트 · 주석 · 커밋 메시지 |
| "요구사항 위반이다" | 요구사항 원문의 주체가 이것인가 | 요구사항 원문 재독 |
| "실수로 섞인 변경이다" | 동반 변경이 있나 | 같은 커밋의 테스트 · 문서 diff |
| "회귀다" | base 에 그 방어가 정말 있었나 | base 원본(Gate 4.7-A Origin Verification) |

반증되면 severity 를 내리거나 제외하고 근거를 남긴다. ⛔ 테스트 파일이 diff 에 있으면 **연다** — 인지 · 의도 함의는 테스트가 가장 싸게 반증한다(Curate 재검증 브리프에도 같은 지시가 있다).

---

## Session-added Assets Application (Checkpoint 직전)

> `modules/review-checks.md` 검증 4-O(fz-review)에서 이식. ⛔ 새 게이트가 아니다 — Checkpoint 절차의 한 항목이다.
> ⚠️ *[candidate: evidence 1 session — 참고 관찰 · 판정에 넣지 않는다]*

**발동**: 이 세션에서 메모리·스킬·가이드·모듈을 **추가 또는 수정**한 경우.

```
1. 본 세션에서 추가/수정한 자산 목록화 (memory/feedback_*.md · SKILL.md · modules/*.md · guides/*.md)
2. 각 자산이 명시하는 검증 항목을 이번 리뷰에 실제 적용했는지 확인
3. 미적용 → **관찰 기록** `missed_session_asset` — ⛔ **severity를 부여하지 않는다.** Lead가 작성만 하고 적용 안 한 사실을 리포트 "관찰 사항"에 남긴다
```

⛔ **severity 미부여 이유**: 이 항목은 표본 1건 candidate다. severity를 붙이면 `major`가 verdict에 반영되어 **참고 관찰이라고 선언한 규칙이 즉시 판정을 바꾼다** — `guides/prompt-optimization.md §4`의 "체크리스트 행 추가 반사" 안티패턴이다. 승격하려면 원장 항목(`modules/promotion-ledger.md`)부터 만들고, 그때 severity를 논한다.

왜: 자산을 만드는 것과 그 자산으로 자기 작업을 검증하는 것은 **비대칭**이다. 작성이 적용을 보장하지 않는다.
⛔ 이 검사는 *이번 세션에 추가된* 자산만 본다 — 이전 세션의 자산 미적용은 대상이 아니다(그건 해당 자산 자체의 트리거 소관).

## Checkpoint (Gates 완료 후)

게이트 실행 완료 후 반드시 파일로 저장:

```
${WORK_DIR}/synthesized-issues.json  — 병합된 이슈 (Dedup+투표+게이트 검증 결과 — 투표 산식은 § MergeContract § 9) · Confidence Matrix 를 만들었으면 최상위 matrix(마크다운 문자열)를 함께 싣는다 — dict 모양 {issues, matrix}
${WORK_DIR}/review-index.md          — Compact Recovery 엔트리포인트
```


---

## MergeContract — 발견을 어떻게 병합·판정하는가

**보장**: 최종 판정 규칙이 문서에 있고 Lead 의 즉흥 판단에 의존하지 않는다.

⛔ **이 절이 병합의 SSOT 다.** 다른 문서와 어긋나면 여기가 이긴다. GPT `reverse` 는 §6 대로 **`question` 전환**이다 — 이종 검증에 삭제 권한을 주지 않는다.

> 배경: 한 실행에서 Lead 가 문서에 없는 `[L실측] 우선` 규칙을 그 자리에서 만들어 썼다. 그것으로 3건이 살아났고 렌즈가 못 찾아 Lead 가 직접 발굴한 2건도 들어갔다 — 최종 14건 중 5건이 **문서화되지 않은 판단**에 의존했다. 계약을 세우는 목적은 그 5건을 죽이는 것이 아니라 **정식 경로로 살리는 것**이다.

### 1. 입력원

누가 보는지는 `modules/peer-review-tiers.md` § 구성 표가 정본이다. 병합에는 그 눈들의 발견과 **Lead 실측**(§4)이 들어온다. 직접 띄운 눈은 id 앞부분으로 가른다 — GPT 를 대신한 새 Claude 는 `fresh:`, 구조 눈은 `arch:` 다(깊은 실행은 렌즈에 들어 있다).

### 2. 렌즈 상태 — 3분한다

`scheduled`(예정대로 실행) · `skipped`(그 깊이에 원래 없음) · `failed`(실행 실패)

⛔ **`skipped` 와 `failed` 를 같은 "결측"으로 묶지 않는다.** 기본에 렌즈가 없는 것은 설계이고, 깊은 실행에서 렌즈가 null 인 것은 장애다. 판정이 달라야 한다 — 전자는 정상 경로, 후자는 신뢰도 감쇠 대상이다.

### 3. dedup 키

`파일` + `line_range 겹침` + `discoveryAxis`. 축이 다르면 같은 자리라도 별건이다 — 한 줄이 구조 문제이면서 동시성 문제일 수 있다.

실측: 축을 빼고 위치만 보면 충돌 7건 중 **5건이 교차축 별건**이었다 — 세 렌즈가 신규 파일 헤더 라인에
서로 다른 주제를 앵커해 위치만 겹쳤다.

### 4. Lead 실측의 자격

Lead 발견이 렌즈 판정을 이기려면 **증거 형식**을 갖춰야 한다.

| 요건 | 내용 |
|---|---|
| 대상 | 렌즈가 받은 입력 **밖**의 파일·심볼 |
| 방법 | 직접 Read 또는 결정론 명령(grep·git show)의 실제 출력 |
| 기록 | 리포트에 `[L실측]` 표기 + 무엇을 어떻게 확인했는지 1줄 |

⛔ 렌즈가 이미 본 자리를 다시 본 것은 자격이 없다. 그것은 재확인이지 독립 증거가 아니다.

### 5. Lead 단독 발견 (렌즈 0건)

§4 자격을 갖추면 **입장한다**. 렌즈가 못 찾았다는 사실은 기각 사유가 아니다 — 렌즈에 없는 축이거나 입력 밖이었을 수 있다.

⚠️ 단 `discoveryAxis` 를 반드시 부여한다. 그래야 "어느 축이 렌즈에서 비어 있었나"가 집계에 남는다.

### 6. GPT verdict 처리

| verdict | 처리 |
|---|---|
| `agree` | found_by 에 추가 |
| `supplement` | 근거 보강, 판정 유지 |
| `challenge` | Lead 가 실측으로 판정. 기각하면 사유 기록 |
| `reverse` | ⛔ 자동 제거 금지 — **`question` 으로 전환**하고 판별 방법(oracle)을 적는다 |
| `abstain` | 판정 보류 = 근거 부족 신호 — `agree` 로 올리지 않고 `reverse` 와 같이 **`question` 으로 전환**한다(무엇을 재면 갈리는지 적는다 · F-153) |

⛔ `reverse` 를 자동 제거로 만들면 이종 검증이 **삭제 권한**을 갖는다. 코드로 결판나지 않는 사안이 조용히 사라진다.

### 7. origin·severity 보정 순서

`origin 판정` → `pre-existing 이면 suggestion 으로 cap` → `improvement 는 cap 없이 non-blocking 표기` → `GPT verdict 반영` → `disposition 결정`

순서를 지킨다. severity 를 먼저 정하면 origin 이 그것을 못 내린다.

### 8. disposition

`include` · `question` · `observation` · `exclude`

| 값 | 언제 |
|---|---|
| `include` | 코드 증거로 확정. 수정 요청 |
| `question` | 코드로 결판나지 않음. 판별 oracle 을 함께 적는다 |
| `observation` | 사실이나 이 PR 의 책임이 아님 |
| `exclude` | 실측으로 기각. 사유 기록 |

### 9. confidence 산식 — ⛔ 깊이마다 다르다

| 경로 | 산식 |
|---|---|
| 기본 | **2-vote** (Lead + GPT) · 1/2(한쪽만 찾은 후보): GPT 단독 = Lead `[L실측]` 1줄이면 final = GPT 값 · Lead 단독 = Curate 교차 판정(peer-da) agree 면 final = Lead 값 · 아니면 Lead 처분 · Votes 칸 = `1/2 (gpt)` · `1/2 (lead)`(F-795). GPT 를 못 쓰면 둘째 표는 새 Claude 다 — 같은 계열이라 둘 다 찾아도 확신을 올리지 않고, 한쪽만 찾았으면 Lead 가 코드로 확인해 처분한다(`1/2 (fresh)`). 구조 눈의 발견은 투표하지 않고 Lead 가 처분한다 |
| 깊은 실행 | **3-vote**(아래 산식) + Stage2 교차 + Stage3 DA 반영 |
| 강등 (다른 눈을 하나도 못 띄움) | 투표 없음 — Lead 판정 + §4 자격 · `[단일 렌즈 — 교차검증 없음]` · confidence ×0.7 |

**깊은 실행의 투표** — 표는 렌즈 셋이 갖는다. dedup 은 §3 키로 먼저 하고, 서로 충돌하는 이슈("확장성 부족" 과 "오버엔지니어링")를 짚어 둔다. GPT 는 표가 아니라 Matrix 의 GPT 열이다 — GPT 만 찾은 후보는 1/3 행처럼 Lead 가 `[L실측]` 로 확인한다.

```
투표 로직:
├─ 3/3 동의: final = avg × 0.85 → INCLUDE
│   └─ ⚠️ 3/3 동의는 신뢰를 증폭하지 않고 오히려 0.85로 할인한다.
│      동일 Gather 데이터를 공유하면 같은 오류에 전원 동의한다 → ⛔ **Fact Verification Gate 재확인.**
├─ 2/3 동의: final = avg × 0.9 → INCLUDE (소수 의견 주석)
│   └─ 소수 반박이 있으면 해당 에이전트의 근거를 우선 검토
├─ 1/3 동의: 투표 산식을 쓰지 않는다 — 옛 계수(0.6 배 · 0.7 배) 뒤 임계 70 은 confidence 상한 100 에서 도달할 수 없었다(F-038)
│   └─ Lead 가 그 근거 위치를 직접 Read · 결정론 명령으로 확인하고 `[L실측]` 1줄(MergeContract § 4 형식)을 남기면 INCLUDE(final = 그 렌즈 값)
│      · 확인 못 하면 observation(EXCLUDE 아님 — 렌즈를 나눈 목적이 단독 발견이다) · ⛔ 계수 · 임계를 고치면 상한 100 을 넣어 역산 1회
└─ 0/3: EXCLUDE
```

⛔ **깊은 실행의 반환에는 빈 판정이 섞일 수 있다** — 렌즈나 반론이 실패해도 필드는 남는다. 교차를 받지 않은 이슈는 `crossVerdict: unreviewed`, 반론을 받지 않은 이슈는 `counterVerdict: unchallenged` 이고 `finalSeverity` 는 원본 severity 다. 반환 `stage2Ran` 이 `false` 면 교차가, `stage3Ran` 이 `false` 면 반론이 돌지 않은 것이다 — 그 열을 "미수행"으로 적고 "이의 없음"으로 읽지 않는다.

교차 조정은 `finalSeverity` 에 이미 들어 있다 — `crossSeverity` 가 있으면 그 값, 없으면 원본이다. `crossSeverity` 는 조정이 있었다는 표시로 남는다.

⛔ **한 finding 이 판정을 두 개 받을 수 있다** — `correctness` issue 는 arch·quality **양쪽**
교차 입력에 들어간다(단독 major 도 검증을 받게 하려고). 그래서 판정 개수는 finding 종류에 따라 다르다.

| 판정 수 | `crossVerdict` | `crossSeverity` | `crossVerdicts[]` |
|---|---|---|---|
| 0 | `unreviewed` | 없음 | 없음 |
| 1 | 그 verdict | `adjust` 일 때만 | 없음 |
| 2 · 판정 일치 | 그 verdict | 제안 중 **더 심한 쪽** | 없음 |
| 2 · 판정 갈림 | **`contested`** | **없음** (원본 severity 유지) | **있음** — 렌즈별 원본 판정 |

⛔ **갈렸을 때 스크립트가 고르지 않는다.** 승자를 정하는 코드는 계약 밖에서 투표하는 것이다. `contested` 는 **판정 유보**이지 기각이 아니다 —
Lead 가 `crossVerdicts[]` 를 읽고 § 4(Lead 실측의 자격)로 판정한다.

⛔ id 로 덮어쓰지 않는다. 덮어쓰면 **concat 순서가 판정을 정한다** — 뒤에 온 렌즈가
앞의 판정을 조용히 지우고, 같은 입력이 순서만 달라도 결과가 바뀐다.
(`correctness` 를 교차 입력에 넣기 전에는 두 렌즈가 서로 다른 id 만 봐서 충돌이 없었다.)

⛔ `contested` 는 `distribution.fpFlagged` 에 **안 들어간다.** 한 렌즈가 `false_positive` 라 해도
다른 렌즈가 갈렸으면 깨끗한 오탐이 아니다. 대신 `distribution.contested` 로 건수가 보인다 —
0 이 아니면 `crossVerdicts[]` 를 읽어야 한다는 신호다.

회귀: `tests/workflows/s2-cross-merge.js` (원본 `>>> PURE:cross-merge` 블록 추출 실행)

### 10. 결정론 병합 — `scripts/review_merge.py`

§3·§6·§7 가운데 **기계로 결판나는 부분**을 스크립트가 한다. 판정은 Lead 에 남는다.

⊕ 병합본은 `--out "${WORK_DIR}/merged.json"` 으로 남긴다 — Curate 가 `candidates[]` 를 후보 원본으로 읽어 "조용히 사라진 후보" 를 센다(SKILL.md § Step: Curate · `scripts/check_comment_worthy.py`).

스크립트가 하는 일:
- §3 키로 그룹을 묶는다 — ⛔ 후보를 지우지 않는다(입력 후보 수 = 출력 후보 수, AC-4). 후보 경로는 먼저 diff 경로로 푼다(basename · `./` · git 따옴표 · 탭 꼬리 — `diff_anchors.resolve_path` 와 같은 의미)
- 그룹마다 누가 찾았는지 귀속한다 — `both` · `claude_only` · `gpt_only`
- 근거를 재실측한다 — 증거의 인용(백틱 구간, 없으면 전문 · 심볼 도구 보고 줄은 뺀다)이 그 파일 hunk 에 공백 정규화 후 전부 있어야 `evidenceVerified`. 없으면 `hold` 로 두고 지우지 않는다. ⛔ file 이 없거나 diff 에서 경로를 못 푼 후보는 전 파일을 뒤지지 않고 `hold` + 사유(`evidenceNote`)다
- §6 `reverse` 를 `question` + oracle 로 바꾸고, `challenge` 와 `contested` 는 Lead 확인으로 표시한다. `question` 의 게시 등급은 `hold` 이고 보고서에는 `question` 목록에만 싣는다
- §7 pre-existing 을 suggestion 으로 cap 한다(원본 severity 는 남긴다)
- 게시 등급을 매긴다 — craft 항목은 ruleRef 가 있고 confidence 80 이상일 때만 `post`(확신도가 낮으면 suggestion 채널), confidence 80 미만 결함은 `hold`

Lead 에 남는 일: disposition `include` · `observation` · `exclude` 결정(⛔ 스크립트는 `exclude` 를 매기지 않는다) · 그룹의 대표 선택과 문장 · `hold` 를 §4 자격으로 되살릴지 · `challenge`·`contested` 의 실측 판정

입력원 계약:
- Claude 렌즈 반환(`peer-review.js` 의 반환 또는 직접 띄운 눈의 지적)과 diff 는 필수다
- **GPT 독립 첫 패스**(S13 — R-C 에서 배선)는 격리 dir 의 `head/` 스냅샷을 보므로, 경로의 `head/` 접두를 벗겨 레포 경로로 맞춘 뒤 §3 키를 비교한다
- ⛔ GPT 독립 입력이 없으면 사유(`--gpt-unavailable`)를 요구한다 — 없으면 exit 2. 조용히 Claude 단독으로 병합하지 않는다
- ⛔ 오염 표시(`contaminated` · `contamination`)가 붙은 GPT 입력은 거부한다 — 독립 첫 패스가 아니다(AC-2)
- craft 항목(`craftAxis`)은 결함과 같은 그룹에 넣지 않는다 — 별 채널이다
- ⛔ 입력 계약을 어기면 거부한다(exit 1) — severity 는 네 값 · confidence 는 0-100 숫자(생략 가능) · 후보 id 는 겹치지 않는다(`reviews` 입력은 겹친 id 에 렌즈를 붙여 가른다) · verdict 는 §6 표의 값이고 대상이 Claude 후보에 있다. 알아보지 못하는 형태(`findings`·`issues` 배열이 없는 GPT 입력 · 그 배열이 없는 리뷰)는 exit 2 — 0건으로 세지 않는다

회귀: `--self-test` · `--check-fixture tests/fixtures/peer-review/tier2-merge`(기대 후보 수 · 그룹 수는 그 폴더의 `merge-expect.json`)

### 회귀 검증

`tests/fixtures/peer-review/tier2-merge/` — 24건 입력 → 14건 기대. 계약을 바꿀 때 이 입력으로 같은 disposition 이 나오는지 본다.
결정론 병합(§10)은 같은 입력 24건을 모두 보존하고 14개 그룹으로 묶는다 — `expected-output.json` 의 14건은 투표를 거친 병합(깊은 실행 식)이라 스크립트 출력과 1:1 로 비교하지 않는다.

⛔ 그 fixture 는 **오염된 브리프**로 실행된 자료다. seed 파생 항목의 기대값은 `include` 가 아니라 `question`/`observation` 이다 (`modules/evidence-collection.md` § InputHygiene 참조).

---

## 기본 실행의 게이트

⛔ **렌즈를 띄우지 않는 것은 절차 생략이지 검증 생략이 아니다.** 아래는 두 깊이가 똑같이 돈다.

- Gate 4.4 ~ 4.10 — 각 Gate 의 조건이 맞을 때. **4.7-S 증상 관측 지점**(방어 도달 축 포함)과 **4.9 `[관례 이탈]` 형제 대조**(F-516)도 든다
- **Coverage Gate** · **Negative-Result Gate** — Confidence Matrix 와 따로 돈다. 강등된 실행은 Matrix 를 만들지 않으므로 거기에 묶으면 이슈가 분모 없이 나간다
- **MergeContract** — 위 절이 전 경로의 정본이다

기본 실행이 다른 것은 셋이다.

- **InputHygiene** — 차단이 아니라 탐지 · 표시 + 강등이다(`modules/evidence-collection.md` § InputHygiene)
- **Confidence Matrix** — 2-vote 다(§ 9 기본 행 · Lead + 다른 눈). 강등된 실행은 만들지 않는다(F-121)
- **Stage 2 교차 · Stage 3 반론** — 없다. 설계이므로 "미적용" 으로 적고, 돌다 실패한 "미수행" 과 가른다(§ 2 `skipped` · `failed`)

GPT 를 불렀으면 채택률을 적는다 — 기록이고 판정에 쓰지 않는다.

**값싼 자가 점검** — 리포트 전에 자기 서술을 훑는다. `modules/cross-validation.md` § Coverage Gate 의 트리거 어휘가 있으면 분모를 댄다. `유일` · `이것만` · `형제 N/N` · `0건` 처럼 같은 뜻으로 쓴 말도 함께 본다.

