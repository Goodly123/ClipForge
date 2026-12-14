// Native analysis helper. Pixels, sentences and results stay on this Mac.
import Foundation
import Vision
import NaturalLanguage

let input = FileHandle.standardInput
func send(_ object: Any) throws {
    var data = try JSONSerialization.data(withJSONObject: object)
    data.append(10)
    FileHandle.standardOutput.write(data)
}

if CommandLine.arguments.contains("--embed") {
    guard let embedding = NLEmbedding.sentenceEmbedding(for: .english) else {exit(2)}
    while let text = readLine() {
        try send(embedding.vector(for: text) ?? [])
    }
    exit(0)
}
let width = Int(CommandLine.arguments[1])!
let height = Int(CommandLine.arguments[2])!
let size = width * height * 4
let color = CGColorSpaceCreateDeviceRGB()
let faces = VNDetectFaceLandmarksRequest()
let people = VNDetectHumanRectanglesRequest()
people.upperBodyOnly = true
while true {
    var data = Data()
    while data.count < size {
        let part = input.readData(ofLength: size - data.count)
        if part.isEmpty { exit(0) }
        data.append(part)
    }
    try autoreleasepool {
        guard let provider = CGDataProvider(data: data as CFData),
            let image = CGImage(width: width, height: height, bitsPerComponent: 8,
                bitsPerPixel: 32, bytesPerRow: width*4, space: color,
                bitmapInfo: CGBitmapInfo(rawValue:CGImageAlphaInfo.noneSkipLast.rawValue),
                provider: provider, decode:nil, shouldInterpolate:false, intent:.defaultIntent)
            else { exit(3) }
        let handler = VNImageRequestHandler(cgImage:image)
        do { try handler.perform([faces]) } catch { exit(4) }
        var boxes = [[Double]]()
        for face in faces.results ?? [] where face.confidence >= 0.60 {
            let rect = face.boundingBox
            let mouth = face.landmarks?.innerLips?.normalizedPoints.map { $0.y } ?? []
            let open = (mouth.max() ?? 0) - (mouth.min() ?? 0)
            let eye = face.landmarks?.leftEye?.normalizedPoints.first?.y ?? 0.65
            boxes.append([rect.midX,1-rect.midY,rect.width,rect.height,open,
                          1-rect.minY-eye*rect.height,Double(face.confidence)])
        }
        if boxes.isEmpty {
            do { try handler.perform([people]) } catch { exit(4) }
            for person in people.results ?? [] where person.confidence >= 0.72 {
                let r = person.boundingBox
                boxes.append([r.midX,1-r.midY,r.width,r.height,-1,1-r.maxY+0.25*r.height,Double(person.confidence)])
            }
        }
        try send(boxes)
    }
}
