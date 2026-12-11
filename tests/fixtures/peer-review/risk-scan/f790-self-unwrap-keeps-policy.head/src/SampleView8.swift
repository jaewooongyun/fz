struct SampleLayout2: View {
    var body: some View {
        content
            .sampleValue3(SampleKey1.self) { anchor in
                SampleReader7 { proxy in
                    Color.clear
                        .onChange(of: anchor.map { proxy[$0].minY }) { y in
                            guard let y = y, !sampleScrolling6 else { return }
                            delegate?.scrollMinY(y)
                        }
                }
            }
            .sampleValue3(SampleKey5.self) { anchor in
                SampleReader7 { proxy in
                    Color.clear
                        .onChange(of: anchor.map { proxy[$0].minY }) { y in
                            guard let y = y, !sampleScrolling6 else { return }
                            delegate?.listMinY(y)
                        }
                }
            }
    }

    func reportsVisibleRows(_ sampleDs9: Set<UUID>) -> some View {
        Color.clear
            .onChange(of: sampleDs9) { newValue in
                delegate?.sampleBands4(newValue)
            }
    }
}
