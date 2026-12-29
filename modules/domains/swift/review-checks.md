# Swift 리뷰 점검

> fz-review · fz-peer-review 의 `[언어 팩]` 항목과 `modules/safety-audit.md` · `modules/review-checks.md` · `modules/peer-review-gates.md` 가 Swift 코드에서 볼 꼴이다. 절차와 판정은 그 문서들이 갖고, 여기는 Swift 로 적었을 때의 모양만 둔다.

## 목차

- [진입점](#진입점)
- [동시성 감사의 꼴](#동시성-감사의-꼴)
- [화면 코드](#화면-코드)
- [weak unwrap 후보 모으기](#weak-unwrap-후보-모으기)
- [프로토콜과 디폴트 파라미터](#프로토콜과-디폴트-파라미터)
- [컴파일러 진단 확인](#컴파일러-진단-확인)
- [오류 경로의 라이브러리 시맨틱](#오류-경로의-라이브러리-시맨틱)
- [상속 사슬](#상속-사슬)
- [이름 규칙](#이름-규칙)

---

## 진입점

모듈화 변경에서 보는 앱 진입점은 AppDelegate · SceneDelegate · UIWindow extension 과 전역 hook 이다.

## 동시성 감사의 꼴

`modules/safety-audit.md` 의 절차 번호를 따른다. 적힌 줄이 그 단계에서 Swift 로 찾을 모양이다.

2. 각 타입: `static let shared` / `static let instance` 패턴 확인 (싱글톤 여부)
   a. 모든 stored `var` property에 동기화 보호 확인 (`@MainActor` / `actor` / `NSLock` / `os_unfair_lock` / `OSAllocatedUnfairLock` / `DispatchQueue` serial)
   c. `deinit` 존재 → **"singleton_deinit_dead_code" (severity: Minor)**
5. **@Published property이면 (Level 2 — 권장)**:
   a. 쓰기 경로가 main thread인지 확인
   b. background 쓰기 → **"published_background_mutation" (severity: Major)**
   a. 외부 SDK 객체를 `?.` optional chaining으로 호출하는 패턴 식별
   a. `Task { }` 또는 `Task.detached { }` 블록 내에서 `self.property = value` 패턴 식별 (싱글톤 여부 불문)
   c. Main thread 소비자 존재 + `MainActor.run` 밖에서 쓰기 → **"task_property_write_race" (severity: Major)**
   d. 특히 "리뷰어 조언으로 MainActor 범위를 줄이는" 상황에서 발생 — 순수 연산만 밖으로, side effect는 안에 유지

체크리스트의 Swift 꼴이다.

- [ ] 싱글톤 deinit 존재 시 dead code 확인?
- [ ] @Published 쓰기가 main thread에서 발생?
- [ ] Task 내부에서 self.property 쓰기가 MainActor.run 밖에 있지 않은가? (소비자가 Main thread인 경우)

## 화면 코드

fz-review 검증 5 의 발동 토큰은 diff 추가 줄의 View 준수 · `body` · `@State` · `@Binding` 이다(파일 이름 아님).

- SwiftUI View body 구조 변경 → 레이아웃 영향
- @State/@Binding 변경 → 데이터 흐름 무결성

## weak unwrap 후보 모으기

프로젝트 규칙이 weak unwrap 금지를 선언하면 `python3 "${FZ_PLUGIN_ROOT}/scripts/collect_weak_unwrap.py" <변경 Swift 파일 + weak 선언 파일>`
   로 후보를 전수로 모은다(if · guard · while · `cond, let` · `else if cond, let` · 축약 · case let). 0건이면 출력의 형태 목록을 그대로 적는다
   — '이 형태 목록에서 0건' 이지 '위반 없음' 이 아니다.

## 프로토콜과 디폴트 파라미터

- `func foo(bar: Bool = false)`는 `func foo()` 요구사항을 만족시키지 않음
- 의도적 호환이면 → 파라미터 없는 오버로드 래퍼 추가 필요

> RIBs 아키텍처: ViewController에서 PresentableListener 프로토콜을 선언하고 Interactor가 구현.
> 시그니처 변경 시 두 파일 모두 diff에 포함되어야 한다. Interactor만 변경 시 incremental build 성공 → clean build 실패.

## 컴파일러 진단 확인

`modules/peer-review-gates.md` Gate 4.6 이 컴파일로 확인하는 주장의 낱말은 `경고` · `warning` · `Sendable` · `sending` · `actor isolation` · `@MainActor` 다.

```bash
xcrun --sdk iphonesimulator swiftc -emit-sil -o /dev/null -strict-concurrency=complete -swift-version 5 -target arm64-apple-ios{최소 버전}-simulator minimal_repro.swift
```

- 화면 프레임워크를 쓰지 않는 조각은 `xcrun swiftc -emit-sil …` 로 충분하다(`--sdk` · `-target` 만 뺀 같은 인자)
- `-typecheck` 는 sending 경고를 내지 않는다 — 진단을 재려면 `-emit-sil` 까지 간다
- Swift 6 모드는 같은 진단을 error 로 내고, 격리 위반은 Swift 5 모드에서도 대개 error 다. 판정은 언어 모드마다 따로 하고, 한 모드에서 주장한 진단이 나왔으면 다른 모드의 무관한 error 로 뒤집지 않는다
- Swift 6 모드도 추가 확인한다: `-swift-version 6`

## 오류 경로의 라이브러리 시맨틱

`modules/peer-review-gates.md` Gate 4.8 이 오류 경로를 따질 때 댄다. Kingfisher/URLSession 콜백에서 오류를 스트림으로 옮기는 자리가 대표다.

- Kingfisher 8 `retrieveImage` 자체는 throws이지만, 호출부에서 `try?`로 감싸면 Single에게 에러 전달 안 됨
- RxSwift `flatMapLatest` + `subscribe()` (onError 없음): 업스트림이 error emit 불가면 안전

## 상속 사슬

`modules/peer-review-gates.md` Gate 4.6.5 와 code-auditor 관점 6 의 속성 관찰자는 `willSet` · `didSet` 이다. diff 에 class init · willSet/didSet 변경이 있거나 이슈 글에 willSet/didSet 이 있으면 발동한다.

런타임 이름 호출을 여는 선언은 `@objc dynamic` 이다. 참조 0건으로 Dead Code 를 확정하기 전에 본다.

## 이름 규칙

`modules/review-checks.md` 검증 4-N 의 다섯 축을 Swift 로 읽은 것이다. 참조: 메모리 `Swift API Design Guidelines 교훈` — Apple Swift API Design Guidelines 5축 self-check.

- 새 식별자 추출: Grep `"^(\+\s*)?(func|private func|fileprivate func|public func|class|struct|enum|let|var) "`
- (a) 반환값 있는데 동사형 → 위반 (예: getOrder(), checkOrder())
- (b) `X or Y` 형태 → 위반 (예: orderOrLog, getOrCreate)
- (d) `-ed/-ing` rule 위반 (mutating ↔ non-mutating 짝 부재) → 위반
- (f) 도메인 심볼에 API 버전이 박힘 → 위반 (예: `OrderHistoryV3Response`·`orderHistoryV3Page`·"v3" 주석)
- 권고는 Apple 정합 이름으로 제시한다 (예: orderOrLog → verifiedOrder)
