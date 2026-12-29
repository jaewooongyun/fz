# Swift 품질 리뷰 기준

> 품질 눈(`review-quality`)과 품질 감사 기준이 Swift 코드에 더하는 것이다. Lead 가 브리프의 `언어 팩` 줄로 이 파일의 경로를 준다.
> 라이브러리별 항목은 코드베이스에서 그 라이브러리를 실제로 쓸 때만 적용한다.

## 목차

- [동시성](#동시성)
- [라이브러리 시맨틱](#라이브러리-시맨틱)
- [컴포넌트 역할 경계 예시](#컴포넌트-역할-경계-예시)
- [화면 코드](#화면-코드)
- [권장 API](#권장-api)
- [리액티브 프레임워크 생명주기 이슈](#리액티브-프레임워크-생명주기-이슈)

---

## 동시성

- actor isolation 경계 위반 여부
- Sendable conformance 적절성

## 라이브러리 시맨틱

- **Kingfisher 8 async API**: `retrieveImage(with:)` async throws. 호출부에서 `try?`로 감싸면 에러가 호출자에게 전달되지 않음 → 에러 전파 이슈 주장 시 반드시 호출부 `try?` 여부 확인
- **Kingfisher 8 콜백 기본 큐**: Kingfisher 7/8 completion callback 기본값은 `.mainCurrentOrAsync`. `Task { }` 전환 시 @MainActor 없으면 thread가 달라짐 → UI 접근 regression 가능
- **`@MainActor @objc` 조합**: ObjC 런타임은 Swift actor isolation을 인식하지 못함. @objc 메서드에 @MainActor를 붙여도 ObjC 호출자가 임의 스레드에서 호출 가능
- **`static var computed`**: 매 접근마다 새 인스턴스 생성. 싱글톤/공유 캐시 의도면 `static let`으로 수정 필요 → regression
- **싱글톤 가변 상태**: `static let shared` + mutable `var` → 동기화 메커니즘 필수. `DispatchQueue.main.async` 쓰기면 "모든 읽기도 main인가?" 역추적 필수. `plugin-refs.md` § 역방향 감지 트리거 참조
- **싱글톤 deinit**: `static let shared` + `private init()` → deinit 내 정리 로직(cancel, removeObserver)은 dead code

## 컴포넌트 역할 경계 예시

탐지 패턴:
```swift
// 네비게이션 컴포넌트에 비즈니스 로직
class OrderDetailRouter: OrderDetailRouting {
    func didSelectOrder(_ order: Order) {
        self.viewModel.process(order)  // <- 비즈니스 로직 컴포넌트 역할 침범
    }
}

// 비즈니스 로직 컴포넌트에서 직접 UI 조작
class OrderDetailInteractor: OrderDetailInteractable {
    func didBecomeActive() {
        presenter.setLoading(true)
        fetchData()  // OK
        view.backgroundColor = .red  // <- View 역할 침범
    }
}
```

## 화면 코드

### SwiftUI Passive View 원칙

- `@State`가 비즈니스 상태를 직접 관리 → 위반 (비즈니스 로직 컴포넌트로 이동 필요)
- `@StateObject`로 UseCase 직접 보유 → 위반 (DI를 통한 주입 필요)
- View 내 네트워크 호출, DB 접근 → 즉시 위반

```swift
// 금지 패턴
struct OrderListView: View {
    @State private var orders: [Order] = []

    var body: some View {
        List(orders) { order in ... }
            .onAppear {
                Task { orders = try await orderRepository.fetch() }  // <- View에서 직접 호출
            }
    }
}
```

### SwiftUI weak var → strong reference 주의

```swift
// 금지 — strong reference 생성으로 메모리 누수
weak var listener: SomeListener?

var body: some View {
    if let listener = listener {  // <- strong ref 생성!
        SomeView(listener: listener)
    }
}

// 올바른 패턴 — optional 그대로 전달
var body: some View {
    SomeView(listener: listener)  // optional 전달, weak 유지
        .onAppear { listener?.doSomething() }  // optional chaining
}
```

## 권장 API

프로젝트 최소 지원 버전 기준이다(CLAUDE.md 참조). 대상 diff 의 신규 작성 코드에만 적용한다.

**Tier 1 — 필수 (위반 시 반드시 지적)**
| 구버전 API | 권장 대체 | 비고 |
|-----------|----------|------|
| `NavigationView` | `NavigationStack` | iOS 16+ |
| `if/else` expressions | `if/switch` expressions | Swift 5.9+ |
| callback 중심 비동기 | `async/await` | iOS 15+ |
| `some`/`any` 불명시 | 명시적 표기 필수 | Swift 5.7+ |

**Tier 2 — 권장 (적극 권고, 예외 허용)**
| 구버전 API | 권장 대체 | 비고 |
|-----------|----------|------|
| `ObservableObject` | `@Observable` | iOS 17+ |
| `@Published var` | `@Observable` 타입의 일반 `var` | @Observable 전환 시 |
| ScrollView 위치 추적 | `scrollPosition` | iOS 17+ |
| `foregroundColor` | `foregroundStyle` | iOS 15+ |

> **중요**: `ObservableObject → @Observable`은 공식 deprecated가 아닙니다.
> "권장 전환"으로 표시하되 강제하지 마세요. 기존 코드베이스와의 일관성 고려.

**Tier 3 — 권고 (Swift 6 마이그레이션 시 정보 제공 수준)**
| 항목 | 내용 |
|------|------|
| `typed throws` | Swift 6 준비 |
| `@MainActor` | 명시적 Main thread 보장 |
| `Sendable` | 동시성 안전성 |
| `any` 명시적 표기 | Swift 6 필수화 준비 |

## 리액티브 프레임워크 생명주기 이슈

```swift
// DisposeBag/AnyCancellable 해제 순서 불일치
class SomeInteractor {
    private var disposeBag = DisposeBag()
    private var cancellables = Set<AnyCancellable>()

    deinit {
        // cancellables는 자동 해제되지만
        // disposeBag 해제 전에 cancellables가 먼저 해제되면
        // RxSwift 스트림이 Combine 결과를 참조할 때 crash 가능
    }
}
```

- `scheduler` 혼용 탐지: `MainScheduler.instance` + `.receive(on: DispatchQueue.main)` 동시 사용
