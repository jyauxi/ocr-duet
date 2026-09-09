// make-multipage.swift — regenerates Fixtures/multipage.pdf (3 pages, self-made).
// Run: swift Fixtures/make-multipage.swift Fixtures/multipage.pdf

import AppKit
import Foundation

let outPath = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "Fixtures/multipage.pdf"

let pageRect = CGRect(x: 0, y: 0, width: 612, height: 792)  // US letter, points
var mediaBox = pageRect
let url = URL(fileURLWithPath: outPath) as CFURL
guard let context = CGContext(url, mediaBox: &mediaBox, nil) else {
    fatalError("cannot create PDF context at \(outPath)")
}

let titleFont = NSFont(name: "Helvetica-Bold", size: 24)!
let bodyFont = NSFont(name: "Helvetica", size: 14)!

func draw(_ text: String, font: NSFont, at point: CGPoint) {
    let attributed = NSAttributedString(
        string: text,
        attributes: [.font: font, .foregroundColor: NSColor.black])
    let line = CTLineCreateWithAttributedString(attributed)
    context.textPosition = point
    CTLineDraw(line, context)
}

func page(title: String, lines: [String]) {
    context.beginPDFPage(nil)
    context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    context.fill(pageRect)
    var y: CGFloat = 720
    draw(title, font: titleFont, at: CGPoint(x: 72, y: y))
    y -= 44
    for line in lines {
        if !line.isEmpty {
            draw(line, font: bodyFont, at: CGPoint(x: 72, y: y))
        }
        y -= 24
    }
    context.endPDFPage()
}

page(
    title: "Fused Demo — Page One",
    lines: [
        "This is the first page of a three page document.",
        "The fused pipeline reads every page in a single generation.",
        "",
        "Marker check: alpha bravo charlie delta.",
    ])

page(
    title: "Fused Demo — Page Two",
    lines: [
        "The second page carries different words than the first.",
        "A ring shaped cache keeps memory flat while output grows.",
        "",
        "Marker check: echo foxtrot golf hotel.",
    ])

page(
    title: "Fused Demo — Page Three",
    lines: [
        "The third and final page closes the document.",
        "Transcription should continue without a fresh session.",
        "",
        "Marker check: india juliett kilo lima.",
        "End of fused demo document.",
    ])

context.closePDF()
print("wrote \(outPath)")
