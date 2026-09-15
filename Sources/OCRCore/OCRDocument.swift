// OCRDocument.swift
// ocr-duet
//
// What the pipeline can OCR: a PDF, one image file, or a directory of image files
// read as pages. Image files reach the model as `.url` inputs, exactly as the
// reference goldens were captured, so a PNG fixture produces the same tensor here as
// in the harness that blessed it; PDF pages are rasterized by PDFKit at 2×.

import CoreGraphics
import CoreImage
import Foundation
import ImageIO
import MLXLMCommon
import UniformTypeIdentifiers

/// A document the pipeline can OCR.
public enum OCRDocument: Sendable, Equatable {
    /// A PDF; pages are rendered at 2× (see ``OCRPipeline/renderPage(of:index:scale:)``).
    case pdf(URL)
    /// One image file, read as a single page.
    case image(URL)
    /// A directory of image files, one page each, ordered by file name.
    case imageDirectory(URL, pages: [URL])

    /// File extensions read as image pages. Lower-case, no dot.
    public static let imageExtensions: Set<String> = ["png", "jpg", "jpeg", "tif", "tiff"]

    /// Classifies `url` by what is at it: a directory becomes ``imageDirectory`` (only
    /// files with an image extension count, sorted by name), an image extension
    /// becomes ``image``, and anything else is treated as a PDF and validated when
    /// its pages are read.
    public init(url: URL) throws {
        var isDirectory: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDirectory) else {
            throw OCRError.notAPDF(url)
        }
        if isDirectory.boolValue {
            let entries = try FileManager.default.contentsOfDirectory(
                at: url, includingPropertiesForKeys: nil, options: [.skipsHiddenFiles])
            let pages = entries
                .filter { Self.imageExtensions.contains($0.pathExtension.lowercased()) }
                .sorted { $0.lastPathComponent < $1.lastPathComponent }
            guard !pages.isEmpty else { throw OCRError.emptyDocument(url) }
            self = .imageDirectory(url, pages: pages)
        } else if Self.imageExtensions.contains(url.pathExtension.lowercased()) {
            self = .image(url)
        } else {
            self = .pdf(url)
        }
    }

    /// The URL the document was opened from.
    public var url: URL {
        switch self {
        case .pdf(let url), .image(let url), .imageDirectory(let url, _): url
        }
    }

    /// The name `--check` uses for the expected file: the file's stem, or the
    /// directory's name.
    public var stem: String {
        switch self {
        case .pdf(let url), .image(let url): url.deletingPathExtension().lastPathComponent
        case .imageDirectory(let url, _): url.lastPathComponent
        }
    }

    public var pageCount: Int {
        switch self {
        case .pdf(let url): OCRPipeline.pageCount(of: url)
        case .image: 1
        case .imageDirectory(_, let pages): pages.count
        }
    }

    /// The page as the model input the processor receives. Image files are passed
    /// by URL so the engine decodes them itself; PDF pages are rasterized here.
    public func pageInput(at index: Int) throws -> UserInput.Image {
        switch self {
        case .pdf(let url):
            return .ciImage(CIImage(cgImage: try OCRPipeline.renderPage(of: url, index: index)))
        case .image(let url):
            guard index == 0 else { throw OCRError.pageRenderFailed(index) }
            return .url(url)
        case .imageDirectory(_, let pages):
            guard pages.indices.contains(index) else { throw OCRError.pageRenderFailed(index) }
            return .url(pages[index])
        }
    }

    /// The page as a bitmap: what the preview shows and what `--dump-pages` writes.
    public func renderPage(at index: Int) throws -> CGImage {
        switch self {
        case .pdf(let url):
            return try OCRPipeline.renderPage(of: url, index: index)
        case .image(let url):
            guard index == 0 else { throw OCRError.pageRenderFailed(index) }
            return try Self.loadImage(url, index: index)
        case .imageDirectory(_, let pages):
            guard pages.indices.contains(index) else { throw OCRError.pageRenderFailed(index) }
            return try Self.loadImage(pages[index], index: index)
        }
    }

    /// Writes every page as `page-NN.png` into `directory` (created if needed) and
    /// returns the files written. This is how a PDF fixture gets a Python reference:
    /// the reference runs on the very bitmaps the Swift path fed the model.
    @discardableResult
    public func dumpPages(to directory: URL) throws -> [URL] {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        return try (0 ..< pageCount).map { index in
            let file = directory.appending(path: String(format: "page-%02d.png", index + 1))
            let image = try renderPage(at: index)
            guard
                let destination = CGImageDestinationCreateWithURL(
                    file as CFURL, UTType.png.identifier as CFString, 1, nil)
            else { throw OCRError.pageRenderFailed(index) }
            CGImageDestinationAddImage(destination, image, nil)
            guard CGImageDestinationFinalize(destination) else {
                throw OCRError.pageRenderFailed(index)
            }
            return file
        }
    }

    private static func loadImage(_ url: URL, index: Int) throws -> CGImage {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
            let image = CGImageSourceCreateImageAtIndex(source, 0, nil)
        else { throw OCRError.pageRenderFailed(index) }
        return image
    }
}
