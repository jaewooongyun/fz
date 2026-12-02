## 요청 원문

목록 화면을 더한 PR 리뷰 부탁

## 목표 구조
- 화면 상태는 저장소 하나에 모으고 화면은 읽기만 한다 — 닻: `src/feature/Ref.swift`
- 레거시 화면의 @State 목록은 옮기는 중이다 — 닻: `src/legacy/OldView.swift` · `src/legacy/Gone.swift`
