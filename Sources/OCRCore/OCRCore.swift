// OCRCore.swift
// ocr-duet
//
// The pipeline both frontends share: local model pack → PDF pages → streamed OCR text.
// API surface read from the pinned branch at 53b39ef (Libraries/MLXVLM/README.md
// "Tried DeepSeek-OCR Hub packs", ChatSession.streamResponse, DeepseekOCRProcessor
// mode/tiling context) — see plans/two-pane-demo.md.

import CoreGraphics
import CoreImage
import Foundation
import Hub
import MLXLMCommon
import MLXVLM
import PDFKit
import Tokenizers

/// The model families the CLI can exercise.
public enum OCRModelKind: String, CaseIterable, Sendable, Identifiable {
    case deepseek
    case unlimited
    case deepseek2 = "deepseek-ocr-2"
    case unlimited2 = "unlimited-ocr-2"

    public static let demoModels: [Self] = [.deepseek, .unlimited]

    public var id: String { rawValue }

    public var displayName: String {
        switch self {
        case .deepseek: "DeepSeek-OCR 4bit"
        case .unlimited: "Unlimited-OCR 6bit"
        case .deepseek2: "DeepSeek-OCR-2 8bit"
        case .unlimited2: "Unlimited-OCR-2 8bit"
        }
    }

    /// Hugging Face repo id: the pack downloaded when no local copy is present, and
    /// the name looked for under the local models directory. DeepSeek-OCR uses the
    /// 4-bit pack — the one the Python references were made with, and the one whose
    /// grounding output both sides agree on (see docs/model-notes.md); the mode
    /// selector still comes from the branch's registered id, ``registryID``.
    public var hubID: String {
        switch self {
        case .deepseek: "mlx-community/DeepSeek-OCR-4bit"
        case .unlimited: "mlx-community/Unlimited-OCR-6bit"
        case .deepseek2: "mlx-community/DeepSeek-OCR-2-8bit"
        case .unlimited2: "mlx-community/Unlimited-OCR-2-8bit"
        }
    }

    /// Environment variable naming an explicit pack directory for this model.
    /// Set it to point the demo at a pack that lives somewhere else.
    public var directoryEnvironmentKey: String {
        switch self {
        case .deepseek: "OCRDUET_DEEPSEEK_PATH"
        case .unlimited: "OCRDUET_UNLIMITED_PATH"
        case .deepseek2: "OCRDUET_DEEPSEEK2_PATH"
        case .unlimited2: "OCRDUET_UNLIMITED2_PATH"
        }
    }

    /// Root of the plain `<org>/<name>` pack layout, if you keep one.
    ///
    /// This is a convenience for people who store packs as ordinary directories
    /// rather than in the Hugging Face cache — not a convention anyone else has to
    /// adopt. `$OCRDUET_MODELS_DIR` moves it; the default is `~/models`. Nothing
    /// breaks when the directory does not exist: resolution falls through to the
    /// Hub, which serves an already-cached snapshot without downloading.
    public static let modelsDirectoryEnvironmentKey = "OCRDUET_MODELS_DIR"

    /// Local pack directory for this model under the root above.
    public func localPackDirectory(
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) -> URL {
        let root = environment[Self.modelsDirectoryEnvironmentKey].flatMap {
            $0.isEmpty ? nil : URL(fileURLWithPath: ($0 as NSString).expandingTildeInPath)
        }
        return (root ?? FileManager.default.homeDirectoryForCurrentUser.appending(path: "models"))
            .appending(path: hubID)
    }

    /// Rough download size — the weights plus the `*.json`/`*.jinja` files the
    /// factory fetches (`modelDownloadPatterns`). Measured from the packs on
    /// disk 2026-09-10; the `.py` files in each repo are not fetched.
    public var approximateDownloadBytes: Int64 {
        switch self {
        case .deepseek: 2_460_000_000
        case .unlimited: 3_200_000_000
        case .deepseek2, .unlimited2: 4_100_000_000
        }
    }

    /// Human-readable form of ``approximateDownloadBytes`` ("≈2.8 GB").
    public var approximateDownloadSize: String {
        "≈" + String(format: "%.1f GB", Double(approximateDownloadBytes) / 1_000_000_000)
    }

    /// Where this model's weights come from for a given run.
    ///
    /// Order: an explicit directory (`--model-path`, or the model's
    /// ``directoryEnvironmentKey`` environment variable) — which must exist, or
    /// the run fails rather than silently downloading something else; then the
    /// local pack under `~/models`; then the Hub.
    ///
    /// `ignoringLocalPacks` skips straight to the Hub, so a machine that has the
    /// packs can still exercise what a first-time user gets.
    public func resolveSource(
        explicitDirectory: URL? = nil,
        ignoringLocalPacks: Bool = false,
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) throws -> OCRModelSource {
        if ignoringLocalPacks { return .hub(id: hubID) }
        if let explicitDirectory {
            guard FileManager.default.fileExists(atPath: explicitDirectory.path) else {
                throw OCRError.overrideMissing("--model-path", explicitDirectory)
            }
            return .directory(explicitDirectory)
        }
        if let path = environment[directoryEnvironmentKey], !path.isEmpty {
            let url = URL(fileURLWithPath: (path as NSString).expandingTildeInPath)
            guard FileManager.default.fileExists(atPath: url.path) else {
                throw OCRError.overrideMissing("$\(directoryEnvironmentKey)", url)
            }
            return .directory(url)
        }
        let localPack = localPackDirectory(environment: environment)
        if FileManager.default.fileExists(atPath: localPack.path) {
            return .directory(localPack)
        }
        return .hub(id: hubID)
    }

    /// The mode selector this pack's mlx-swift-lm registry entry declares —
    /// `ModelConfiguration.defaultPrompt`, which is `Free OCR.` for DeepSeek-OCR and
    /// `document parsing.` for Unlimited-OCR.
    ///
    /// The prompt is a mode selector for these models, not an instruction, and each pack
    /// has its own vocabulary of them. Reading the value from the registry instead of
    /// hard-coding one string is what keeps each model inside the mode the PR-473 branch
    /// registers for it: the demo used to send Unlimited's `document parsing.` to both,
    /// so the canary's DeepSeek leg ran outside its registered mode. See
    /// docs/model-notes.md for what each selector picks and what it measurably changes.
    ///
    /// The fallback only fires for an id the registry does not know, which cannot happen
    /// for these two packs.
    public var registeredDefaultPrompt: String {
        let registered = VLMModelFactory.shared.configuration(id: registryID).defaultPrompt
        return registered.isEmpty ? OCRPipeline.documentParsingPrompt : registered
    }

    /// The id the PR-473 branch registers for this model family, which is where the
    /// mode selector comes from. The branch registers one quantization per family
    /// (`VLMRegistry.deepseekOCR5bit`, `VLMRegistry.unlimitedOCR6bit`); the selector is a
    /// property of the family, not of the quantization, so the lookup keys on this id
    /// even when ``hubID`` names a different pack of the same weights.
    public var registryID: String {
        switch self {
        case .deepseek: "mlx-community/DeepSeek-OCR-5bit"
        case .unlimited: "mlx-community/Unlimited-OCR-6bit"
        case .deepseek2: "mlx-community/DeepSeek-OCR-2-8bit"
        case .unlimited2: "mlx-community/Unlimited-OCR-2-8bit"
        }
    }

    public struct FusedSettings: Sendable {
        public let chunkPages: Int?
        public let maxTokens: Int
        public let repetitionGuard: (ngramSize: Int, windowSize: Int)?
        public let prompt = OCRPipeline.fusedPrompt
        public let mode = OCRMode.base
        public let temperature: Float = 0
    }

    public var fusedSettings: FusedSettings? {
        switch self {
        case .deepseek, .deepseek2:
            nil
        case .unlimited:
            FusedSettings(
                chunkPages: OCRPipeline.fusedChunkPages, maxTokens: 32768,
                repetitionGuard: (
                    SlidingWindowNoRepeatNGramProcessor.unlimitedOCRNgramSize,
                    SlidingWindowNoRepeatNGramProcessor.unlimitedOCRMultiPageWindow
                ))
        case .unlimited2:
            FusedSettings(chunkPages: nil, maxTokens: 16384, repetitionGuard: nil)
        }
    }

    /// Processor context: the crop mode. Each pack's processor owns its gundam tile cap
    /// (9 DeepSeek, 32 Unlimited), so no cap is passed here.
    func additionalContext(mode: OCRMode) -> [String: any Sendable] {
        DeepseekOCRProcessor.modeContext(mode.processorMode)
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

/// Where a model pack comes from for a given run — see
/// ``OCRModelKind/resolveSource(explicitDirectory:environment:)``.
public enum OCRModelSource: Sendable, Equatable {
    /// A pack already on disk: an explicit override or the local `~/models` copy.
    case directory(URL)
    /// A Hugging Face repo id, downloaded (or read from the HF cache) on load.
    case hub(id: String)
}

/// Progress reports from ``OCRPipeline/load(_:directory:onEvent:)``. A first run
/// with no local pack downloads several GB, so a frontend has to be able to say
/// what it is fetching and roughly how large.
public enum OCRLoadEvent: Sendable {
    /// Loading from a pack that is already on disk.
    case usingLocalPack(URL)
    /// The Hugging Face cache already holds this repo — nothing is downloaded.
    case usingCachedSnapshot(id: String, directory: URL)
    /// No local pack and nothing cached: fetching this repo from the Hub.
    case downloading(id: String, approximateSize: String, cache: URL)
    /// Download progress. `totalBytes` is 0 before the file list is known.
    ///
    /// Bytes so far are `fraction * totalBytes`, not a separate counter: the
    /// downloader attaches one child `Progress` per file to a parent, so the
    /// parent's `fractionCompleted` tracks bytes in flight while its
    /// `completedUnitCount` only advances as whole files land — a 2.8 GB weights
    /// file would read 0.01 GB for an hour and then jump.
    case downloadProgress(fraction: Double, totalBytes: Int64)
}

public enum OCRError: LocalizedError {
    case notAPDF(URL)
    case emptyDocument(URL)
    case pageRenderFailed(Int)
    case packMissing(URL)
    case overrideMissing(String, URL)
    case invalidHubID(String)
    case tokenizerSnapshotMissing(String)
    case authorsEvalMissingToken(String)
    case fusedUnsupported(OCRModelKind)
    case followUpNeedsSinglePage
    case followUpNeedsImage
    case followUpCacheNotReused
    case authorsEvalMissingEOS

    public var errorDescription: String? {
        switch self {
        case .notAPDF(let url): "Not a readable PDF: \(url.path)"
        case .emptyDocument(let url): "PDF has no pages: \(url.path)"
        case .pageRenderFailed(let index): "Could not render page \(index + 1)"
        case .packMissing(let url): "Model pack not found at \(url.path)"
        case .overrideMissing(let origin, let url):
            "\(origin) points at \(url.path), which does not exist"
        case .invalidHubID(let id):
            "Invalid Hugging Face repository id: '\(id)'. Expected 'namespace/name'."
        case .tokenizerSnapshotMissing(let id):
            "No cached tokenizer snapshot for \(id). Use --model-path to point to a local pack."
        case .authorsEvalMissingToken(let token):
            "The pack's tokenizer lacks the token '\(token)' required by --authors-eval."
        case .fusedUnsupported(let kind): "\(kind.displayName) has no fused mode."
        case .followUpNeedsSinglePage:
            "--follow-up requires a single page (an image or a one-page PDF) as the document."
        case .followUpNeedsImage:
            "--follow-up requires an image file for turn 2."
        case .followUpCacheNotReused:
            "--follow-up check failed: turn 2 did not report any cached prompt tokens."
        case .authorsEvalMissingEOS:
            "The pack has no end-of-sequence token for --authors-eval."
        }
    }
}

/// Counts raw text with the pack's tokenizer, including its configured special tokens.
public struct OCRTokenCounter: Sendable {
    private let tokenizer: any Tokenizers.Tokenizer

    /// Loads only the tokenizer from a local pack or an existing Hub snapshot.
    public static func load(
        _ kind: OCRModelKind = .deepseek,
        directory: URL? = nil
    ) async throws -> Self {
        let tokenizerDirectory: URL
        switch try kind.resolveSource(explicitDirectory: directory) {
        case .directory(let directory):
            tokenizerDirectory = directory
        case .hub(let id):
            guard let snapshot = HubDownloader.cachedSnapshot(for: id) else {
                throw OCRError.tokenizerSnapshotMissing(id)
            }
            tokenizerDirectory = snapshot
        }
        let configuration = LanguageModelConfigurationFromHub(modelFolder: tokenizerDirectory)
        guard let tokenizerConfig = try await configuration.tokenizerConfig else {
            throw Tokenizers.TokenizerError.missingConfig
        }
        let tokenizerData = try await configuration.tokenizerData
        var data = tokenizerData.dictionary(or: [:])
        if let preTokenizer = data["pre_tokenizer"] {
            data["pre_tokenizer"] = escapeSplitNewlines(preTokenizer)
        }
        return Self(tokenizer: try AutoTokenizer.from(
            tokenizerConfig: tokenizerConfig, tokenizerData: Config(data)))
    }

    /// swift-transformers drops literal newlines in character classes, causing counts to
    /// disagree with the Hugging Face tokenizer used for the paper's token buckets.
    static func escapeSplitNewlines(_ preTokenizer: Config) -> Config {
        guard var fields = preTokenizer.dictionary() else { return preTokenizer }
        if fields["type"] == "Split", var pattern = fields["pattern"]?.dictionary(),
            let regex = pattern["Regex"]?.string()
        {
            pattern["Regex"] = Config(regex
                .replacingOccurrences(of: "\r", with: #"\r"#, options: .literal)
                .replacingOccurrences(of: "\n", with: #"\n"#, options: .literal))
            fields["pattern"] = Config(pattern)
        } else if fields["type"] == "Sequence", let children = fields["pretokenizers"]?.array() {
            fields["pretokenizers"] = Config(children.map(escapeSplitNewlines))
        }
        return Config(fields)
    }

    public func count(in text: String) -> Int {
        tokenizer.encode(text: text, addSpecialTokens: true).count
    }
}

/// A loaded model pack plus the PDF → streamed-text pipeline.
public struct OCRPipeline: Sendable {
    public let kind: OCRModelKind
    private let container: ModelContainer

    /// Unlimited-OCR's grounded-layout selector (no trailing space), and the fallback
    /// for an id the registry does not know. Not a global default: each model's own
    /// selector is ``OCRModelKind/registeredDefaultPrompt``.
    public static let documentParsingPrompt = "document parsing."

    /// The selector this pipeline's model is registered with — what a run uses when the
    /// caller passes no prompt.
    public var defaultPrompt: String { kind.registeredDefaultPrompt }

    /// Fused-multipage mode selector (Python Unlimited `infer_multi`).
    public static let fusedPrompt = "Multi page parsing."

    /// How many `[[x1, y1, x2, y2]]` boxes the port's own parser finds in `output` —
    /// `DeepseekOCRSpecialTokens.parseDetections(from:)`, the API the branch ships for
    /// grounding output. A grounding fixture that yields zero here means the model's
    /// real output and the port's parser have parted ways.
    public static func detectionCount(in output: String) -> Int {
        DeepseekOCRSpecialTokens.parseDetections(from: output).count
    }

    /// Marker the fused stream emits between pages (observed in the PR-473
    /// multipage golden). Consumers advance page tracking on each occurrence;
    /// it can straddle chunk boundaries, so scan accumulated text, not chunks.
    public static let pageMarker = "<PAGE>"

    /// Marker emitted between pages of a multi-page PDF.
    public static func pageSeparator(pageNumber: Int) -> String {
        "\n\n----- page \(pageNumber) -----\n\n"
    }

    /// Loads a model pack, resolving where it comes from first.
    ///
    /// An explicit `directory` (or the model's environment override) wins; then a
    /// local pack under `~/models`; otherwise the pack is downloaded from the
    /// Hugging Face Hub by model id, through the factory's normal
    /// ``MLXLMCommon/Downloader`` path. `onEvent` reports which of those happened
    /// and — on a first-run download — what is being fetched and how big it is.
    public static func load(
        _ kind: OCRModelKind,
        directory: URL? = nil,
        ignoringLocalPacks: Bool = false,
        onEvent: @escaping @Sendable (OCRLoadEvent) -> Void = { _ in }
    ) async throws -> OCRPipeline {
        let container: ModelContainer
        switch try kind.resolveSource(
            explicitDirectory: directory, ignoringLocalPacks: ignoringLocalPacks)
        {
        case .directory(let dir):
            onEvent(.usingLocalPack(dir))
            container = try await VLMModelFactory.shared.loadContainer(
                from: dir, using: TransformersTokenizerLoader())

        case .hub(let id):
            if let cached = HubDownloader.cachedSnapshot(for: id) {
                onEvent(.usingCachedSnapshot(id: id, directory: cached))
            } else {
                onEvent(
                    .downloading(
                        id: id, approximateSize: kind.approximateDownloadSize,
                        cache: HubDownloader.cacheDirectory))
            }
            // The registry entry for a known id carries the branch's own defaults;
            // an unknown id would come back as a plain ModelConfiguration(id:).
            let configuration = VLMModelFactory.shared.configuration(id: id)
            container = try await VLMModelFactory.shared.loadContainer(
                from: HubDownloader(), using: TransformersTokenizerLoader(),
                configuration: configuration,
                progressHandler: { progress in
                    onEvent(
                        .downloadProgress(
                            fraction: progress.fractionCompleted,
                            totalBytes: progress.totalUnitCount))
                })
        }
        return OCRPipeline(kind: kind, container: container)
    }

    private init(kind: OCRModelKind, container: ModelContainer) {
        self.kind = kind
        self.container = container
    }

    /// Resolve the settings against the tokenizer of the loaded pack.
    public func authorsEval(mode: OCRMode, prompt: String? = nil) async throws -> OCRAuthorsEval {
        let tokenizer = await container.tokenizer
        let settings = try kind.authorsEvalSettings(mode: mode, prompt: prompt) { token in
            guard let id = tokenizer.convertTokenToId(token),
                tokenizer.convertIdToToken(id) == token
            else { return nil }
            return id
        }
        let configuration = await container.configuration
        guard let eosTokenID = tokenizer.eosTokenId ?? configuration.eosTokenIds.min() else {
            throw OCRError.authorsEvalMissingEOS
        }
        return OCRAuthorsEval(settings: settings, eosTokenID: eosTokenID, kind: kind)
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
    ///
    /// `prompt` defaults to the model's own registered selector
    /// (``OCRModelKind/registeredDefaultPrompt``); pass one to override it.
    public func transcribe(
        pdfAt url: URL,
        pageIndex: Int? = nil,
        mode: OCRMode = .gundam,
        prompt: String? = nil,
        maxTokens: Int = 8192
    ) -> AsyncThrowingStream<String, Error> {
        transcribe(
            documentAt: url, pageIndex: pageIndex, mode: mode, prompt: prompt,
            maxTokens: maxTokens)
    }

    /// ``transcribe(pdfAt:pageIndex:mode:prompt:maxTokens:)`` for any ``OCRDocument``:
    /// a PDF, an image file, or a directory of image pages.
    public func transcribe(
        documentAt url: URL,
        pageIndex: Int? = nil,
        mode: OCRMode = .gundam,
        prompt: String? = nil,
        maxTokens: Int = 8192,
        authorsEval: OCRAuthorsEval? = nil,
        stats: OCRGenerationStats? = nil
    ) -> AsyncThrowingStream<String, Error> {
        Self.flattenPages(transcribePages(
            documentAt: url, pageIndex: pageIndex, mode: mode, prompt: prompt,
            maxTokens: maxTokens, authorsEval: authorsEval, stats: stats))
    }

    /// Streams page boundaries and text with zero-based document indices.
    /// With an output directory, completed files are reused and their text is streamed.
    public func transcribePages(
        documentAt url: URL,
        pageIndex: Int? = nil,
        mode: OCRMode = .gundam,
        prompt: String? = nil,
        maxTokens: Int = 8192,
        outputDirectory: URL? = nil,
        authorsEval: OCRAuthorsEval? = nil,
        stats: OCRGenerationStats? = nil,
        onSkip: @escaping @Sendable (String) -> Void = { _ in }
    ) -> AsyncThrowingStream<OCRPageEvent, Error> {
        let kind = kind
        let container = container
        let prompt = authorsEval?.settings.prompt ?? prompt ?? kind.registeredDefaultPrompt
        let maxTokens = authorsEval?.settings.totalLength ?? maxTokens
        var context = kind.additionalContext(mode: mode)
        if mode == .gundam, let authorsEval, kind != .unlimited {
            context[DeepseekOCRProcessor.maxNumTilesContextKey] = authorsEval.settings.tileCap
        }
        return OCRPageOutput.stream(
            documentAt: url, pageIndex: pageIndex, outputDirectory: outputDirectory, onSkip: onSkip
        ) { [context] document, index in
            let page = try document.pageInput(at: index)
            // Keep native resolution for the processor's own resizing and tiling.
            let session = ChatSession(
                container,
                generateParameters: GenerateParameters(maxTokens: maxTokens, temperature: 0),
                components: authorsEval?.components ?? .init(),
                processing: .init(),
                additionalContext: context)
            return Self.streamResponse(session, prompt: prompt, images: [page],
                                       maxTokens: maxTokens, stats: stats)
        }
    }

    /// Sends both user turns through one session, with optional verification of turn 2's cache.
    public func transcribeFollowUp(
        _ followUp: OCRFollowUp, mode: OCRMode, prompt: String, maxTokens: Int,
        requireCacheReuse: Bool, stats: OCRGenerationStats? = nil
    ) -> AsyncThrowingStream<String, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let session = ChatSession(
                        container,
                        generateParameters: GenerateParameters(maxTokens: maxTokens, temperature: 0),
                        processing: .init(),
                        additionalContext: kind.additionalContext(mode: mode))
                    for (index, turn) in followUp.turns(prompt: prompt).enumerated() {
                        try Task.checkCancellation()
                        if index == 1 {
                            continuation.yield(OCRFollowUp.separator)
                        }
                        let image = try turn.document.pageInput(at: 0)
                        var cachedPromptTokens: Int?
                        var generatedTokens: Int?
                        var outputBytes = 0
                        for try await generation in session.streamDetails(to: turn.prompt, images: [image]) {
                            try Task.checkCancellation()
                            if let chunk = generation.chunk {
                                outputBytes += chunk.utf8.count
                                continuation.yield(chunk)
                            }
                            if let info = generation.info {
                                cachedPromptTokens = info.cachedPromptTokenCount
                                generatedTokens = info.generationTokenCount
                            }
                        }
                        if let stats, let generatedTokens {
                            stats.record(generatedTokens: generatedTokens, tokenCap: maxTokens,
                                         outputBytes: outputBytes)
                        }
                        if index == 1 && requireCacheReuse {
                            try OCRFollowUp.requireCacheReuse(cachedPromptTokens: cachedPromptTokens)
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

    /// OCRs a document in base mode using the model's fused settings.
    /// Unlimited-OCR chunks long inputs and emits a page marker between chunks.
    /// Unlimited-OCR-2 sends the entire document in one request.
    public func transcribeFused(
        pdfAt url: URL,
        prompt: String? = nil,
        maxTokens: Int? = nil,
        chunkPages: Int? = nil
    ) -> AsyncThrowingStream<String, Error> {
        transcribeFused(documentAt: url, prompt: prompt, maxTokens: maxTokens, chunkPages: chunkPages)
    }

    /// ``transcribeFused(pdfAt:prompt:maxTokens:chunkPages:)`` for any ``OCRDocument``.
    public func transcribeFused(
        documentAt url: URL,
        prompt: String? = nil,
        maxTokens: Int? = nil,
        chunkPages: Int? = nil,
        stats: OCRGenerationStats? = nil
    ) -> AsyncThrowingStream<String, Error> {
        let container = container
        return AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    guard let settings = kind.fusedSettings else {
                        throw OCRError.fusedUnsupported(kind)
                    }
                    let components: GenerationComponents
                    if let repetition = settings.repetitionGuard {
                        components = GenerationComponents(logitProcessorFactory: {
                            SlidingWindowNoRepeatNGramProcessor(
                                ngramSize: repetition.ngramSize, windowSize: repetition.windowSize)
                        })
                    } else {
                        components = .init()
                    }
                    // Pages render lazily per chunk: a 92-page book at 2× is
                    // ~700 MB of CGImages if rendered up front.
                    let document = try OCRDocument(url: url)
                    let pageCount = document.pageCount
                    guard pageCount > 0 else { throw OCRError.notAPDF(url) }
                    let chunkSize = settings.chunkPages.map { max(chunkPages ?? $0, 1) } ?? pageCount
                    let tokenCap = maxTokens ?? settings.maxTokens
                    for start in stride(from: 0, to: pageCount, by: chunkSize) {
                        try Task.checkCancellation()
                        if start > 0 {
                            continuation.yield(Self.pageMarker)
                        }
                        let chunk = try (start ..< min(start + chunkSize, pageCount)).map {
                            try document.pageInput(at: $0)
                        }
                        let session = ChatSession(
                            container,
                            generateParameters: GenerateParameters(
                                maxTokens: tokenCap,
                                temperature: settings.temperature),
                            components: components,
                            processing: .init(),
                            additionalContext: kind.additionalContext(mode: settings.mode))
                        let stream = Self.streamResponse(
                            session, prompt: prompt ?? settings.prompt, images: chunk,
                            maxTokens: tokenCap, stats: stats)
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
    private static func streamResponse(
        _ session: ChatSession, prompt: String, images: [UserInput.Image],
        maxTokens: Int, stats: OCRGenerationStats?
    ) -> AsyncThrowingStream<String, Error> {
        guard let stats else { return session.streamResponse(to: prompt, images: images) }
        let generations = session.streamDetails(to: prompt, images: images)
        return AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    var generatedTokens: Int?
                    var outputBytes = 0
                    for try await generation in generations {
                        try Task.checkCancellation()
                        if let info = generation.info {
                            generatedTokens = info.generationTokenCount
                        }
                        if let chunk = generation.chunk {
                            outputBytes += chunk.utf8.count
                            continuation.yield(chunk)
                        }
                    }
                    if let generatedTokens {
                        stats.record(generatedTokens: generatedTokens, tokenCap: maxTokens,
                                     outputBytes: outputBytes)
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
