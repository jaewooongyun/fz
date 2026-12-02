import SwiftUI

struct ListView: View {
    @State private var items: [String] = []
    @State private var isLoading = false
    let store: ListStore

    var body: some View {
        List(items, id: \.self) { Text($0) }
            .overlay { if isLoading { ProgressView() } }
            .task { await reload() }
    }

    private func reload() async {
        isLoading = true
        items = await ListService.shared.fetch()
        isLoading = false
    }
}
