# Swift 코드 변환 규칙

> `modules/code-transform-validation.md` 의 절차가 Swift 변환에서 대는 표다. 계획의 Transformation Spec · 구현의 Behavioral Equivalence Check · 리뷰의 검증 4-K 가 같은 표를 읽는다.
> 플러그인: `swift-concurrency@swift-concurrency-agent-skill`(actors · tasks 항목 — `plugin-refs.md` § Swift Concurrency)

## 목차

- [발동 꼴](#발동-꼴)
- [원본 스레드와 After 기본값](#원본-스레드와-after-기본값)
- [변환 표](#변환-표)
- [대조할 때의 꼴](#대조할-때의-꼴)
- [문서에서 찾을 질의](#문서에서-찾을-질의)
- [런타임 제약](#런타임-제약)
- [변경 뒤 남는 구조](#변경-뒤-남는-구조)

---

## 발동 꼴

- 비동기 패턴 변환 (PromiseKit→async/await, Combine→async, callback→async)
- 네트워크 레이어 전환 (Alamofire→URLSession, 레거시 요청 래퍼→Repository)
- UI 프레임워크 전환 (UIKit→SwiftUI, RxSwift→Combine)
- 스레드 모델 변경 (GCD→Swift Concurrency, DispatchQueue→Actor)
- 리뷰 diff 의 감지 토큰: `async/await`, `Task {`, `@MainActor`, `catch`, PromiseKit→async 변환

## 원본 스레드와 After 기본값

| 원본 스레드 | After 기본값 |
|------------|------------|
| `.done { }` (main queue) | `Task { @MainActor in }` 또는 그 문장만 `await MainActor.run` |
| `observe(on: MainScheduler)` | `@MainActor` |
| `DispatchQueue.main.async` | `@MainActor` |
| completion handler (main) | `@MainActor` |

원본이 `.done` 이면 main queue 에서 돌았다는 뜻이다(PromiseKit). 원본 main queue → After @MainActor 를 보장한다.

> ⛔ Scope Minimality 단서: @MainActor **보장**은 필수이나, 블록 **범위**는 실제로 main thread가 필요한 문장에만 한정한다. 원본 `.done { A; B; C }` 중 A만 UI 조작이면 → `@MainActor in { A }` + `B; C`는 블록 외부. 전체 래핑은 기계적 변환. [ablation: scope-min-v1]

## 변환 표

| 원본 패턴 | After 패턴 | 주의사항 |
|----------|-----------|---------|
| `.done { }` (PromiseKit) | `Task { @MainActor in }` 또는 그 문장만 `await MainActor.run` | .done은 main queue. 둘 다 없는 일반 Task는 아님 |
| `.catch { switch case }` | `catch { if case ... }` | enum associated value: `==` 비교 금지, `if case` 필수 |
| `.ensure { }` / `.finally { }` | `try?` 후 순차 실행 | `defer { await }` 는 Swift 6.4 보다 낮은 툴체인에서 컴파일 에러 |
| `.cauterize()` | `try?` | fire-and-forget 동등 |
| `Promise { seal in }` | `async throws -> T` | Promise wrapping 완전 제거 |
| `observe(on: MainScheduler)` | `@MainActor` | RxSwift 스케줄러 → Actor |
| callback `completion:` | `async throws` | continuation bridge 불필요 시 native |

## 대조할 때의 꼴

- Spec "실행 스레드" ↔ 구현의 Task/@MainActor 대조. 원본 main queue → After @MainActor 보장(범위는 필요 문장에만 한정)
- Spec "@MainActor 필수" → diff에 @MainActor(또는 그 문장을 감싼 `MainActor.run`) 존재?
- main queue 변환에 @MainActor · `MainActor.run` 이 모두 없음 → "thread_violation" (Critical)
- 스레드 컨텍스트 불일치 신호: Spec에 "@MainActor 필수" → 구현이 일반 Task(`MainActor.run` 도 없음)
- 래퍼 범위 과잉 신호: 원본 `.done { A; B; C }` → After `MainActor.run { A; B; C }` 전체 래핑
- 래퍼 범위 검사는 이동 래퍼(`Task { @MainActor }` · `MainActor.run`)에만 댄다. `MainActor.assumeIsolated` 같은 단언은 대상이 아니다

## 문서에서 찾을 질의

| 상황 | 조회 | 목적 |
|------|------|------|
| PromiseKit 변환 | `query-docs("PromiseKit done ensure thread")` | .done 스레드 확인 |
| RxSwift 변환 | `query-docs("RxSwift observe scheduler")` | 스케줄러 동작 확인 |
| Alamofire 제거 | `query-docs("Alamofire NetworkReachabilityManager")` | 동기/비동기 특성 |
| Network.framework | `query-docs("NWPathMonitor pathUpdateHandler")` | 비동기 콜백 타이밍 |
| 원본 API 확인 | `query-docs("PromiseKit done thread")` | 원본 동작 |
| After API 예외 주장 | `query-docs("RxSwift BehaviorRelay accept observer thread")` | downstream 스레드 |

## 런타임 제약

- defer+await 는 6.4 보다 낮은 툴체인에서 컴파일 에러다. 6.4(Swift Evolution 제안 0493)부터는 컴파일된다
- 연관값이 있는 enum 의 catch 는 `if case` 로 받는다. @MainActor 위치도 함께 정한다

## 변경 뒤 남는 구조

`modules/lead-reasoning.md` §7 의 잔존물을 Swift 에서 찾는 꼴이다.

| 변경 유형 | 확인할 잔존물 | Grep 꼴 |
|---|---|---|
| DI 제거 | `override init` · stored property · `convenience init` · DI 용 protocol | `override init` |
| 클래스 계층 변경 | override 메서드 · super 호출 · 하위 init | `override func` · `super.` |
