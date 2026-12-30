// 사진의 글자를 읽는다. 쓰는 법: ocr <그림> → 줄마다 `가로비율 세로비율 신뢰도 글자`(비율은 왼쪽 위가 0 0)
import AppKit
import Vision

guard CommandLine.arguments.count == 2,
      let image = NSImage(contentsOfFile: CommandLine.arguments[1])?.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    FileHandle.standardError.write("그림을 열지 못했다\n".data(using: .utf8)!)
    exit(2)
}
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["ko-KR", "en-US"]
do {
    try VNImageRequestHandler(cgImage: image).perform([request])
} catch {
    FileHandle.standardError.write("글자를 읽지 못했다\n".data(using: .utf8)!)
    exit(2)
}
for found in request.results ?? [] {
    guard let text = found.topCandidates(1).first else { continue }
    print(String(format: "%.4f %.4f %.2f", found.boundingBox.midX, 1 - found.boundingBox.midY, text.confidence), text.string)
}
