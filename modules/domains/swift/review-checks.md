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

`modules/safety-audit.md` 의 절차가 Swift 에서 찾을 꼴이다. 판정 이름 · 심각도 · 점검표는 그 문서에 있다.

| 절차 | Swift 에서 찾을 꼴 |
|---|---|
| 2 공유 인스턴스 | `static let shared` · `static let instance` |
| 3-a 동기화 보호 | 모든 stored `var` 에 `@MainActor` · `actor` · `NSLock` · `os_unfair_lock` · `OSAllocatedUnfairLock` · serial `DispatchQueue` 가운데 하나 |
| 3-c 소멸 시점 정리 | `deinit` |
| 5 화면에 알리는 상태 | `@Published` |
| 9-a 비동기 블록 안의 쓰기 | `Task { }` · `Task.detached { }` 안의 `self.property = value` |
| 9-c 주 스레드로 옮기지 않은 쓰기 | `MainActor.run` 밖의 쓰기 |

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

`modules/peer-review-gates.md` Gate 4.8 이 오류 경로를 따질 때 `review-quality.md` § 라이브러리 시맨틱의 Kingfisher · RxSwift 항목을 댄다. Kingfisher/URLSession 콜백에서 오류를 스트림으로 옮기는 자리가 대표다.

## 상속 사슬

`modules/peer-review-gates.md` Gate 4.6.5 와 code-auditor 관점 6 의 속성 관찰자는 `willSet` · `didSet` 이다. diff 에 class init · willSet/didSet 변경이 있거나 이슈 글에 willSet/didSet 이 있으면 발동한다.

런타임 이름 호출을 여는 선언은 `@objc dynamic` 이다. 참조 0건으로 Dead Code 를 확정하기 전에 본다.

## 이름 규칙

`modules/review-checks.md` 검증 4-N 의 다섯 축을 Swift 로 읽은 것이다. 기준은 Apple 의 Swift API Design Guidelines 다.

- 새 식별자 추출: Grep `"^(\+\s*)?(func|private func|fileprivate func|public func|class|struct|enum|let|var) "`
- (a) 반환값 있는데 동사형 → 위반 (예: getOrder(), checkOrder())
- (b) `X or Y` 형태 → 위반 (예: orderOrLog, getOrCreate)
- (d) `-ed/-ing` rule 위반 (mutating ↔ non-mutating 짝 부재) → 위반
- (f) 도메인 심볼에 API 버전이 박힘 → 위반 (예: `OrderHistoryV3Response`·`orderHistoryV3Page`·"v3" 주석)
- 권고는 Apple 정합 이름으로 제시한다 (예: orderOrLog → verifiedOrder)
