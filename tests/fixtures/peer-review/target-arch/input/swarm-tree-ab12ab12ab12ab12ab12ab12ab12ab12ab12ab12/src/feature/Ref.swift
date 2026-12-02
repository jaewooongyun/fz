import Foundation

/// 목표 구조 참조 — 화면 상태는 저장소 하나가 들고 화면은 읽기만 한다.
final class RefStore {
    private(set) var rows: [String] = []

    func load() async -> [String] {
        rows
    }
}
