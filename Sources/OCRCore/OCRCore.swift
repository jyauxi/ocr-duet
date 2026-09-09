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

    /// OCRs the whole document in ONE generation — the Unlimited fused-multipage
    /// path (Python `infer_multi`): every page at 1024² base (no gundam tiles),
    /// prompt ``fusedPrompt``, and the multipage n-gram repetition guard. The
    /// stream emits ``pageMarker`` between pages. The constant-size R-SWA ring
    /// cache is what makes arbitrarily long fused output viable; DeepSeek-OCR
    /// has no such mode, so callers should gate this on `.unlimited`.
    public func transcribeFused(
        pdfAt url: URL,
        prompt: String = OCRPipeline.fusedPrompt,
        maxTokens: Int = 32768
    ) -> AsyncThrowingStream<String, Error> {
        let container = container
        return AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let pages = try Self.renderPages(of: url)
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
                        images: pages.map { .ciImage(CIImage(cgImage: $0)) })
                    for try await chunk in stream {
                        try Task.checkCancellation()
                        continuation.yield(chunk)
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
