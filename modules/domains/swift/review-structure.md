# Swift 구조 리뷰 기준

> 구조 눈(`arch-lens` · `review-arch`)과 구조 비평 기준이 Swift 코드에 더하는 것이다. Lead 가 브리프의 `언어 팩` 줄로 이 파일의 경로를 준다.
> 라이브러리별 항목은 코드베이스에서 그 라이브러리를 실제로 쓸 때만 적용한다.

## 목차

- [상태와 생명주기](#상태와-생명주기)
- [라이브러리 시맨틱](#라이브러리-시맨틱)
- [상속과 계약 · 값과 참조](#상속과-계약--값과-참조)
- [확장성](#확장성)
- [Few-shot](#few-shot)

---

## 상태와 생명주기

- 상태 저장 메커니즘(UserDefaults/Keychain/CoreData 등)이 컴포넌트 라이프사이클에 비해 과도하지 않은가?
- 컴포넌트가 살아있는 동안 유지되는 상태를 영속 저장소에 중복 저장하고 있지 않은가? (RIBs: Interactor 라이프사이클 기준)
- **싱글톤 스레드 접근성**: `static let shared` + `internal` getter → 모듈 내 임의 스레드에서 읽기 가능. main confinement 쓰기가 있어도 읽기 보장 불가 → `@MainActor`/`actor` 전환이 근본 해결. `plugin-refs.md` § 역방향 감지 트리거 참조
- 앱 생명주기 진입점(AppDelegate, SceneDelegate, UIWindow extension)에서 모듈 연동이 올바른가?

## 라이브러리 시맨틱

- **RxSwift `subscribe(onError:)` 누락**: 업스트림 함수가 `async`(non-throws)이고 내부에서 `try?`로 에러를 흡수하면 Single은 error emit 불가 → onError 누락이 regression이 아님
- **RxSwift `subscribe(with:)`**: self를 약하게 캡처하고 클로저 실행 동안만 owner를 강하게 참조. retain cycle 아님. Task { await owner... }는 Task 완료까지 owner를 강하게 보유하지만, 해제 지연이 있을 뿐 lifecycle 위반은 아님
- **Kingfisher 8 Task 스레드**: `Task { }` body는 cooperative thread pool. 구 콜백 기본값은 main queue → @MainActor 없이 UI 접근하면 regression
- **`static var computed` vs `static let`**: computed property는 매번 새 인스턴스 생성 → 싱글톤 의도이면 regression
- **싱글톤 lifecycle**: `static let shared` → deinit은 프로세스 종료 시에만 호출. deinit 내 정리 로직(cancel, removeObserver)은 dead code
- **NWPathMonitor 콜백 스레드**: `pathUpdateHandler`는 `start(queue:)`의 queue에서 실행. main이 아니면 property 쓰기가 background → main thread 읽기와 data race

## 상속과 계약 · 값과 참조

**Protocol Composition vs Inheritance**
- 상속 2단계 이상 발견 → Protocol + Default Implementation 전환 검토
- 다중 상속 불필요한 곳에서 class 사용 → struct + protocol 전환 제안

**Protocol Default Implementation 남용**
- 동일 Protocol에 default impl 10개 이상 → 구현체가 의미 모르고 컴파일되어 런타임 버그 위험
- Default impl이 concrete 타입의 로직을 숨기는 경우 → 명시적 구현 권고

**Generic vs Existential (some/any)**
- `any Protocol` 사용 시 Protocol Witness Table(PWT) 간접 호출 비용 정당화 여부 검토
- `some Protocol`로 대체 가능한 경우 탐지 (단일 구현체 컨텍스트)
- associated type이 있는 Protocol에 `any` 사용 → 컴파일 에러 또는 성능 비용 경고

**Value vs Reference Semantics**
- DTO/Model에 class 사용 → struct 전환 제안 (CoW 이점)
- 비즈니스 로직/라우팅 담당 객체에 struct → 참조 공유 필요하므로 class 유지가 올바름
- `mutating` 메서드가 없는 struct → 불변 처리 가능 여부 확인

## 확장성

**some vs any 확장성 (중요)**
- public API에 `some Protocol` 반환 → 미래에 다형성 확장 불가 (단일 concrete 타입 고정)
- 경고 기준: public/internal 함수의 반환 타입에 `some` 사용 + 확장 가능성 있는 도메인
- 예외: private/fileprivate 범위는 경고 불필요

**@retroactive conformance**
- 외부 타입(서드파티/Foundation)에 Protocol conformance 추가 → 모듈 간 충돌 위험
- `extension SomeExternalType: SomeProtocol {}` 패턴 탐지

**enum 확장성**
- switch에서 `default:` 사용 시 새 case 추가에 무방비 → `@unknown default` 전환 권고
- 단, 의도적 catch-all이면 주석 존재 여부 확인

**Module Boundary**
- `public` 노출이 과도한 경우 탐지 (internal로 충분한 심볼)
- `@testable import` 없이는 접근 불가한 심볼에 의존 → 설계 위험
- `internal` API를 Protocol로 감싸지 않고 직접 노출 → 경계 위반

## Few-shot

### 라이브러리 시맨틱 · 격리

```
BAD: "RxSwift subscribe에 onError가 없습니다."
→ Library Semantics 미적용. subscribe(with:)는 onError 기본 제공

GOOD: "subscribe(with:) 사용은 정상 (self 약참조 + onError 기본 처리).
단, Task { await owner.process() } 내부에서 owner를 completion까지 강참조 —
해제 지연이 발생하지만 lifecycle 위반은 아님. ViewController dismiss 시
진행 중인 Task cancel 여부만 확인 필요."

BAD: "@MainActor 붙었으니 스레드 안전합니다."
GOOD: "@MainActor는 Swift 호출자에게만 적용. @objc 메서드는 ObjC 런타임이
임의 스레드에서 호출 가능 — DispatchQueue.main.async 래핑 필요."
```

### some vs any 확장성 비교

예시 시나리오:

```swift
// PR 변경사항:
// OrderDetailViewPresenter.swift

protocol OrderPresenterProtocol {
    func configure(with order: Order)
    var isLoading: Bool { get }
}

// 문제가 있는 패턴 (public API에 some 사용)
class OrderDetailViewController: UIViewController {
    private var presenter: some OrderPresenterProtocol  // Swift 5.7+에서는 stored property 불가

    func makePresenter() -> some OrderPresenterProtocol {  // <- 문제!
        return OrderDetailPresenter()
    }
}

// 올바른 패턴 (확장성 있는 설계)
class OrderDetailViewController: UIViewController {
    private var presenter: any OrderPresenterProtocol  // Existential → 다형성 허용

    func makePresenter() -> any OrderPresenterProtocol {  // 다른 구현체로 교체 가능
        return OrderDetailPresenter()
    }
}
```

**이 이슈에 대한 올바른 리뷰 판단**:
- `makePresenter()`가 `internal` 메서드이고 현재 구현체가 1개뿐이라면 → `some` 사용은 허용 (성능 이점)
- `makePresenter()`가 `public` 또는 외부 모듈에서 테스트/Mock 교체가 예상된다면 → `any` 전환 권고 (Severity: minor)
- 판단 기준: "이 코드를 사용하는 팀원이 Mock을 주입할 수 있는가?" → No이면 경고

예시 이슈 출력:

```json
{
  "id": "ARCH-002",
  "perspective": "extensibility",
  "file": "OrderDetailViewController.swift",
  "line_range": "23-25",
  "severity": "minor",
  "confidence": 75,
  "description": "public API makePresenter()가 `some OrderPresenterProtocol`을 반환. 미래에 Mock이나 다른 구현체로 교체 불가.",
  "suggestion": "`any OrderPresenterProtocol`로 변경하여 다형성 확보. 성능 민감 구간이면 `internal`로 범위 축소 후 유지."
}
```
