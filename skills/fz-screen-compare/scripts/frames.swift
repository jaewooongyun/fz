// 영상의 장면을 시각과 함께 뽑는다. 쓰는 법: frames <영상> <폴더> <왼쪽> <위> <가로> <세로> <시작 초> <끝 초> → 줄마다 `파일 초`.
// 자리는 보이는 방향의 화소이고 가로가 0 이면 전체다
import AVFoundation
import CoreImage

func stop(_ why: String) -> Never {
    FileHandle.standardError.write((why + "\n").data(using: .utf8)!)
    exit(2)
}
let a = CommandLine.arguments
let box = a.dropFirst(3).compactMap(Double.init)
guard a.count == 9, box.count == 6 else { stop("쓰는 법이 틀렸다") }
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]))
let context = CIContext(options: [.workingColorSpace: NSNull()])
let done = DispatchSemaphore(value: 0)
Task {
    guard let track = try? await asset.loadTracks(withMediaType: .video).first, let reader = try? AVAssetReader(asset: asset) else { stop("영상을 열지 못했다") }
    let output = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
    reader.add(output)
    reader.timeRange = CMTimeRange(start: CMTime(seconds: box[4], preferredTimescale: 600), end: CMTime(seconds: box[5], preferredTimescale: 600))
    // 돌려 찍은 영상은 화소는 그대로 두고 돌릴 방향만 적어 둔다
    let turn = (try? await track.load(.preferredTransform)) ?? .identity
    let way: CGImagePropertyOrientation = turn.b > 0.5 ? .right : turn.b < -0.5 ? .left : turn.a < -0.5 ? .down : .up
    reader.startReading()
    var n = 0
    while let sample = output.copyNextSampleBuffer() {
        guard let pixels = CMSampleBufferGetImageBuffer(sample) else { continue }
        autoreleasepool {
            var image = CIImage(cvPixelBuffer: pixels).oriented(way)
            if box[2] > 0 { image = image.cropped(to: CGRect(x: box[0], y: image.extent.height - box[1] - box[3], width: box[2], height: box[3])) }
            let name = String(format: "%05d.png", n)
            do {
                try context.writePNGRepresentation(of: image, to: URL(fileURLWithPath: a[2] + "/" + name), format: .RGBA8, colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!)
            } catch { stop("장면을 쓰지 못했다") }
            print(name, String(format: "%.4f", CMSampleBufferGetPresentationTimeStamp(sample).seconds))
            n += 1
        }
    }
    if reader.status != .completed { stop("영상을 끝까지 읽지 못했다") }
    done.signal()
}
done.wait()
