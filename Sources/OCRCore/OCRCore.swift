// OCRCore.swift
// deepseek-ocr-demo
//
// The pipeline both frontends share: local model pack → PDF pages → streamed OCR text.
// API surface read from the pinned branch at 7ee04c6 (Libraries/MLXVLM/README.md
// "Tried DeepSeek-OCR Hub packs", ChatSession.streamResponse, DeepseekOCRProcessor
// mode/tiling context) — see plans/two-pane-demo.md.

import CoreGraphics
import CoreImage
import Foundation
import MLXLMCommon
import MLXVLM
import PDFKit

/// The two model packs this demo exercises.
public enum OCRModelKind: String, CaseIterable, Sendable, Identifiable {
    case deepseek
    case unlimited

    public var id: String { rawValue }

    public var displayName: String {
        switch self {
        case .deepseek: "DeepSeek-OCR 5bit"
        case .unlimited: "Unlimited-OCR 6bit"
        }
    }

    /// Local pack directory (plain `<org>/<name>` layout under `~/models`).
    public var defaultDirectory: URL {
        let home = FileManager.default.homeDirectoryForCurrentUser
        switch self {
        case .deepseek:
            return home.appending(path: "models/mlx-community/DeepSeek-OCR-5bit")
        case .unlimited:
            return home.appending(path: "models/majentik/Unlimited-OCR-MLX-6bit")
        }
    }

    /// Processor context: crop mode for both; Unlimited additionally raises the
    /// gundam tiling cap to its Python default (`max_num=32` vs DeepSeek's 9).
    func additionalContext(mode: OCRMode) -> [String: any Sendable] {
        switch self {
        case .deepseek: DeepseekOCRProcessor.modeContext(mode.processorMode)
        case .unlimited: DeepseekOCRProcessor.unlimitedContext(mode.processorMode)
        }
    }
}

/// Crop mode passed through to `DeepseekOCRProcessor.Mode`.
public enum OCRMode: String, CaseIterable, Sendable, Identifiable {
    /// 1024² global view + 640² local tiles for large pages (default).
    case gundam
    /// Global view only, no local tiles.
    case base

    public var id: String { rawValue }

    var processorMode: DeepseekOCRProcessor.Mode {
        switch self {
        case .gundam: .gundam
        case .base: .base
        }
    }
}

public enum OCRError: LocalizedError {
    case notAPDF(URL)
    case emptyDocument(URL)
    case pageRenderFailed(Int)
    case packMissing(URL)

    public var errorDescription: String? {
        switch self {
        case .notAPDF(let url): "Not a readable PDF: \(url.path)"
        case .emptyDocument(let url): "PDF has no pages: \(url.path)"
        case .pageRenderFailed(let index): "Could not render page \(index + 1)"
        case .packMissing(let url): "Model pack not found at \(url.path)"
        }
    }
}

/// A loaded model pack plus the PDF → streamed-text pipeline.
public struct OCRPipeline: Sendable {
    public let kind: OCRModelKind
    private let container: ModelContainer

    /// The prompt is a mode selector for these models, not an instruction.
    /// `document parsing.` (no trailing space) selects document transcription.
    public static let defaultPrompt = "document parsing."

    /// Fused-multipage mode selector (Python Unlimited `infer_multi`).
    public static let fusedPrompt = "Multi page parsing."

    /// Marker the fused stream emits between pages (observed in the PR-473
    /// multipage golden). Consumers advance page tracking on each occurrence;
    /// it can straddle chunk boundaries, so scan accumulated text, not chunks.
    public static let pageMarker = "<PAGE>"

    /// Marker emitted between pages of a multi-page PDF.
    public static func pageSeparator(pageNumber: Int) -> String {
        "\n\n----- page \(pageNumber) -----\n\n"
    }

    /// Loads a model pack from a local directory (no downloads).
    public static func load(
        _ kind: OCRModelKind,
        directory: URL? = nil
    ) async throws -> OCRPipeline {
        let dir = directory ?? kind.defaultDirectory
        guard FileManager.default.fileExists(atPath: dir.path) else {
            throw OCRError.packMissing(dir)
        }
        let container = try await VLMModelFactory.shared.loadContainer(
            from: dir, using: TransformersTokenizerLoader())
        return OCRPipeline(kind: kind, container: container)
    }

    private init(kind: OCRModelKind, container: ModelContainer) {
        self.kind = kind
        self.container = container
    }

    /// Number of pages in the PDF (0 if unreadable — callers that need an error
    /// should render instead).
    public static func pageCount(of url: URL) -> Int {
        PDFDocument(url: url)?.pageCount ?? 0
    }

    /// Renders each PDF page to a CGImage at `scale`× the page's point size.
    ///
    /// 2× (≈144 dpi) keeps a US-letter page at 1224×1584 px — above the 1024²
    /// global view so gundam mode tiles it rather than upsampling. Do not shrink
    /// below the model's useful input scale; the processor handles large pages.
    public static func renderPages(of url: URL, scale: CGFloat = 2.0) throws -> [CGImage] {
        guard let document = PDFDocument(url: url) else { throw OCRError.notAPDF(url) }
        guard document.pageCount > 0 else { throw OCRError.emptyDocument(url) }
        return try (0 ..< document.pageCount).map { try renderPage(document, index: $0, scale: scale) }
    }

    /// Renders one page of a PDF (0-based index).
    public static func renderPage(of url: URL, index: Int, scale: CGFloat = 2.0) throws -> CGImage {
        guard let document = PDFDocument(url: url) else { throw OCRError.notAPDF(url) }
        guard document.pageCount > 0 else { throw OCRError.emptyDocument(url) }
        return try renderPage(document, index: index, scale: scale)
    }

    private static func renderPage(
        _ document: PDFDocument, index: Int, scale: CGFloat
    ) throws -> CGImage {
        guard let page = document.page(at: index) else {
            throw OCRError.pageRenderFailed(index)
        }
        let bounds = page.bounds(for: .mediaBox)
        let width = Int((bounds.width * scale).rounded())
        let height = Int((bounds.height * scale).rounded())
        guard width > 0, height > 0,
            let space = CGColorSpace(name: CGColorSpace.sRGB),
            let context = CGContext(
                data: nil, width: width, height: height,
                bitsPerComponent: 8, bytesPerRow: 0, space: space,
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else {
            throw OCRError.pageRenderFailed(index)
        }
        context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.saveGState()
        context.scaleBy(x: scale, y: scale)
        context.translateBy(x: -bounds.origin.x, y: -bounds.origin.y)
        page.draw(with: .mediaBox, to: context)
        context.restoreGState()
        guard let image = context.makeImage() else {
            throw OCRError.pageRenderFailed(index)
        }
        return image
    }

    /// OCRs a PDF page by page, streaming text chunks as they decode.
    ///
    /// Each page runs in a fresh `ChatSession` (no history bleed between pages —
    /// the models' actual per-page contract). Pass `pageIndex` to OCR a single
    /// page (0-based). Cancelling the consuming task terminates the stream and
    /// stops generation.
    public func transcribe(
        pdfAt url: URL,
        pageIndex: Int? = nil,
        mode: OCRMode = .gundam,
        prompt: String = OCRPipeline.defaultPrompt,
        maxTokens: Int = 8192
    ) -> AsyncThrowingStream<String, Error> {
        let kind = kind
        let container = container
        return AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let pages: [CGImage]
                    if let pageIndex {
                        pages = [try Self.renderPage(of: url, index: pageIndex)]
                    } else {
                        pages = try Self.renderPages(of: url)
                    }
                    for (index, page) in pages.enumerated() {
                        try Task.checkCancellation()
                        if index > 0 {
                            continuation.yield(Self.pageSeparator(pageNumber: index + 1))
                        }
                        // processing: .init() — keep native resolution; the
                        // processor's own contain-resize/tiling is the pipeline.
                        // ChatSession's default would shrink pages to 512².
                        let session = ChatSession(
                            container,
                            generateParameters: GenerateParameters(
                                maxTokens: maxTokens, temperature: 0),
                            processing: .init(),
                            additionalContext: kind.additionalContext(mode: mode))
                        let stream = session.streamResponse(
                            to: prompt, images: [.ciImage(CIImage(cgImage: page))])
                        for try await chunk in stream {
                            try Task.checkCancellation()
                            continuation.yield(chunk)
                        }
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    /// Diagnostic: run a TEXT-ONLY prompt through the model's language tower
    /// (no images, no PDF) and report the prefilled prompt token count via
    /// `onInfo`. Exists to bisect the prefill band bug at token granularity —
    /// docs/fused-long-doc-findings.md §1. Not part of the demo UX.
    public func probeText(
        prompt: String,
        maxTokens: Int = 40,
        onInfo: @escaping @Sendable (Int) -> Void
    ) -> AsyncThrowingStream<String, Error> {
        let container = container
        return AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let session = ChatSession(
                        container,
                        generateParameters: GenerateParameters(
                            maxTokens: maxTokens, temperature: 0),
                        processing: .init())
                    for try await generation in session.streamDetails(to: prompt) {
                        try Task.checkCancellation()
                        if let chunk = generation.chunk {
                            continuation.yield(chunk)
                        }
                        if let info = generation.info {
                            onInfo(info.promptTokenCount)
                        }
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    /// Pages per fused generation. Two independent limits, both measured
    /// (docs/fused-long-doc-findings.md): a prefill-length band of
    /// ~8.2k–8.75k tokens (30–32 pages at 273 tokens/page) that degenerates
    /// from the first token in BOTH models — a branch bug under investigation —
    /// and gradual mid-decode degradation from ~48 pages up. 28 pages
    /// (~7.7k prefill) sits below the band with decode margin (36-page runs
    /// verified clean end to end).
    public static let fusedChunkPages = 28

    /// OCRs the whole document with the Unlimited fused-multipage path (Python
    /// `infer_multi`): every page at 1024² base (no gundam tiles), prompt
    /// ``fusedPrompt``, the multipage n-gram repetition guard, and the
    /// constant-size R-SWA ring decode cache. The stream emits ``pageMarker``
    /// between pages. DeepSeek-OCR has no such mode; gate callers on `.unlimited`.
    ///
    /// Documents longer than `chunkPages` run as sequential fused generations of
    /// at most that many pages, with one synthesized ``pageMarker`` between
    /// chunks so page tracking stays uniform. Chunks don't share context — the
    /// same trade per-page mode makes on every page — because a single fused
    /// generation demonstrably derails past ~36 dense pages (see
    /// docs/fused-long-doc-findings.md). `maxTokens` is a per-chunk budget.
    public func transcribeFused(
        pdfAt url: URL,
        prompt: String = OCRPipeline.fusedPrompt,
        maxTokens: Int = 32768,
        chunkPages: Int = OCRPipeline.fusedChunkPages
    ) -> AsyncThrowingStream<String, Error> {
        let container = container
        return AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    // Pages render lazily per chunk: a 92-page book at 2× is
                    // ~700 MB of CGImages if rendered up front.
                    let pageCount = Self.pageCount(of: url)
                    guard pageCount > 0 else { throw OCRError.notAPDF(url) }
                    let chunkSize = max(chunkPages, 1)
                    for start in stride(from: 0, to: pageCount, by: chunkSize) {
                        try Task.checkCancellation()
                        if start > 0 {
                            continuation.yield(Self.pageMarker)
                        }
                        let chunk = try (start ..< min(start + chunkSize, pageCount)).map {
                            try Self.renderPage(of: url, index: $0)
                        }
                        let session = ChatSession(
                            container,
                            generateParameters: GenerateParameters(
                                maxTokens: maxTokens, temperature: 0),
                            components: GenerationComponents(
                                logitProcessorFactory: {
                                    SlidingWindowNoRepeatNGramProcessor.unlimitedOCRMultiPage()
                                }),
                            processing: .init(),
                            additionalContext: DeepseekOCRProcessor.modeContext(.base))
                        let stream = session.streamResponse(
                            to: prompt,
                            images: chunk.map { .ciImage(CIImage(cgImage: $0)) })
                        for try await piece in stream {
                            try Task.checkCancellation()
                            continuation.yield(piece)
                        }
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
}
