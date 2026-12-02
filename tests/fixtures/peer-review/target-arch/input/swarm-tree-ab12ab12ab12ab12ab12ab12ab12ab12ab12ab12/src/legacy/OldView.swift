import SwiftUI

struct OldView: View {
    @State private var rows: [String] = []

    var body: some View {
        List(rows, id: \.self) { Text($0) }
    }
}
