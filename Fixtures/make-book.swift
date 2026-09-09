// make-book.swift — paginate a plain-text file into a US-letter PDF for long-document
// fused runs (e.g. a Project Gutenberg body with the boilerplate stripped).
// Run: swift Fixtures/make-book.swift <input.txt> <output.pdf> [maxPages] [fontSize]

import AppKit
import Foundation

let args = CommandLine.arguments
guard args.count >= 3 else {
    fatalError("usage: make-book.swift <input.txt> <output.pdf> [maxPages] [fontSize]")
}
let inputPath = args[1]
let outPath = args[2]
let maxPages = args.count > 3 ? Int(args[3]) ?? .max : .max
let fontSize = args.count > 4 ? CGFloat(Double(args[4]) ?? 13) : 13

let text = try String(contentsOfFile: inputPath, encoding: .utf8)

let pageRect = CGRect(x: 0, y: 0, width: 612, height: 792)  // US letter, points
let textRect = pageRect.insetBy(dx: 72, dy: 72)  // 1" margins
var mediaBox = pageRect
let url = URL(fileURLWithPath: outPath) as CFURL
guard let context = CGContext(url, mediaBox: &mediaBox, nil) else {
    fatalError("cannot create PDF context at \(outPath)")
}

let paragraphStyle = NSMutableParagraphStyle()
paragraphStyle.lineHeightMultiple = 1.15
let attributed = NSAttributedString(
    string: text,
    attributes: [
        .font: NSFont(name: "Georgia", size: fontSize) ?? NSFont.systemFont(ofSize: fontSize),
        .foregroundColor: NSColor.black,
        .paragraphStyle: paragraphStyle,
    ])
let framesetter = CTFramesetterCreateWithAttributedString(attributed)

var location = 0
var pages = 0
while location < attributed.length && pages < maxPages {
    context.beginPDFPage(nil)
    context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    context.fill(pageRect)
    let path = CGPath(rect: textRect, transform: nil)
    let frame = CTFramesetterCreateFrame(
        framesetter, CFRange(location: location, length: 0), path, nil)
    CTFrameDraw(frame, context)
    let visible = CTFrameGetVisibleStringRange(frame)
    context.endPDFPage()
    if visible.length == 0 { break }  // nothing fit — avoid an infinite loop
    location += visible.length
    pages += 1
}
context.closePDF()
print("wrote \(outPath): \(pages) pages, \(location)/\(attributed.length) characters")
