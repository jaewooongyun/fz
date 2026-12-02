import Foundation

final class ListStore {
    private(set) var items: [String] = []
    private(set) var isLoading = false

    func replace(_ next: [String]) {
        items = next
        isLoading = false
    }

    func markLoading() {
        isLoading = true
    }
}
