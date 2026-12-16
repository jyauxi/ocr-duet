// OCRDuetCommand.swift
// ocr-duet
//
// CLI front end of OCRCore — proves the pipeline before the app does (CLI-logic-first).
// Streamed text goes to stdout; diagnostics go to stderr so captured output stays clean.

import ArgumentParser
import Darwin
import Foundation
import OCRCore

extension OCRModelKind: ExpressibleByArgument {}
extension OCRMode: ExpressibleByArgument {}

@main
struct OCRDuetCommand: AsyncParsableCommand {
    static let configuration = CommandConfiguration(
        commandName: "ocrduet",
        abstract: "OCR Duet CLI — stream OCR text from a PDF via a local DeepSeek-OCR or Unlimited-OCR pack."
    )

    @Argument(
        help:
            "What to transcribe: a PDF, an image file (png/jpg/tiff), or a directory of image files read as pages in name order."
    )
    var document: String?

    @Option(
        help:
            "Model: deepseek, unlimited, deepseek-ocr-2, or unlimited-ocr-2. Defaults to deepseek. With --check and no model, runs the two original models."
    )
    var model: OCRModelKind?

    @Option(
        help:
            "Model pack directory, overriding both the local ~/models copy and the Hub download. Needs --model, --fused, or --count-tokens."
    )
    var modelPath: String?

    @Flag(
        help:
            "Ignore local packs and fetch the model from the Hugging Face Hub — what a first-time user gets."
    )
    var fromHub = false

    @Option(help: "Crop mode: gundam | base.")
    var mode: OCRMode = .gundam

    @Option(
        help:
            "Prompt — a mode selector for these models, not an instruction. Default: the selected model's registered ModelConfiguration.defaultPrompt (DeepSeek-OCR 'Free OCR.', Unlimited-OCR 'document parsing.'; fused runs use 'Multi page parsing.')."
    )
    var prompt: String?

    @Flag(help: "Use the model authors' per-page evaluation settings. --prompt can override the prompt.")
    var authorsEval = false

    @Flag(
        help: "Fused multipage: Unlimited-OCR uses chunks; Unlimited-OCR-2 sends every page in one request."
    )
    var fused = false

    @Option(help: "Send this image as turn 2 in the same chat. With --check, require cache reuse.")
    var followUp: String?

    @Flag(
        help: "Diff full output against Fixtures/expected/<stem>.<model>.txt; exit 0 on match."
    )
    var check = false

    @Flag(
        help:
            "Fail unless the port's own parser (DeepseekOCRSpecialTokens.parseDetections) finds at least one box in the output — the assertion for grounding fixtures."
    )
    var requireDetections = false

    @Option(
        help:
            "Write each page the model saw as page-NN.png into this directory before transcribing — the bitmaps a Python reference must run on to be comparable."
    )
    var dumpPages: String?

    @Option(help: "Expected-output file for --check (overrides the default location).")
    var expected: String?

    @Option(help: "Generation cap (default: 8192 per page, 32768 per Unlimited-OCR fused chunk, 16384 fused for Unlimited-OCR-2).")
    var maxTokens: Int?

    @Option(help: "Unlimited-OCR fused only: pages per generation (default 28; see docs/fused-long-doc-findings.md).")
    var chunkPages: Int?

    @Option(
        help: "Probe: send this file's text as a TEXT-ONLY prompt (no PDF render, no images) through the selected model's language tower and report prompt token count — used to bisect the prefill band bug at token granularity (docs/fused-long-doc-findings.md §1)."
    )
    var textFile: String?

    @Option(help: "Directory for per-page Markdown files. Reuse files from completed pages.")
    var outDir: String?

    @Option(parsing: .upToNextOption, help: "Count tokens in UTF-8 files using only the tokenizer.")
    var countTokens: [String] = []

    private var explicitModelDirectory: URL? {
        modelPath.map { URL(fileURLWithPath: ($0 as NSString).expandingTildeInPath) }
    }

    @Option(help: "Write generated token counts and caps as JSON after OCR succeeds.")
    var statsFile: String?

    func validate() throws {
        if followUp != nil,
            fused || authorsEval || outDir != nil || textFile != nil || !countTokens.isEmpty
        {
            throw ValidationError(
                "--follow-up cannot be combined with --fused, --authors-eval, --out-dir, --text-file, or --count-tokens.")
        }
        if statsFile != nil && (outDir != nil || textFile != nil || !countTokens.isEmpty
                                || (check && model == nil && !fused)) {
            throw ValidationError("--stats-file needs a single OCR run without --out-dir.")
        }
        if authorsEval && maxTokens != nil {
            throw ValidationError("--authors-eval sets the length limit and cannot be combined with --max-tokens.")
        }
        if authorsEval && (fused || textFile != nil || !countTokens.isEmpty) {
            throw ValidationError("--authors-eval is for per-page OCR and cannot be combined with --fused, --text-file, or --count-tokens.")
        }
        if outDir != nil && (fused || check || textFile != nil) {
            throw ValidationError("--out-dir cannot be combined with --fused, --check, or --text-file.")
        }
        if countTokens.isEmpty {
            guard document != nil else {
                throw ValidationError("Provide a document or use --count-tokens <file>.")
            }
        } else if document != nil || outDir != nil || fused || check || textFile != nil || fromHub {
            throw ValidationError("--count-tokens uses cached or local tokenizers. Pass files with --count-tokens and select a pack with --model or --model-path.")
        }
        if expected != nil && model == nil && !fused {
            throw ValidationError("--expected needs an explicit --model (or --fused).")
        }
        if modelPath != nil && model == nil && !fused && countTokens.isEmpty {
            throw ValidationError("--model-path needs --model, --fused, or --count-tokens.")
        }
        if modelPath != nil && fromHub {
            throw ValidationError("--model-path and --from-hub are mutually exclusive.")
        }
        if fused {
            guard let settings = (model ?? .unlimited).fusedSettings else {
                throw ValidationError("--fused requires Unlimited-OCR or Unlimited-OCR-2.")
            }
            if chunkPages != nil && settings.chunkPages == nil {
                throw ValidationError("--chunk-pages is only available for Unlimited-OCR fused runs.")
            }
        }
    }

    mutating func run() async throws {
        if !countTokens.isEmpty {
            let counter = try await OCRTokenCounter.load(
                model ?? .deepseek, directory: explicitModelDirectory)
            for file in countTokens {
                let text = try String(contentsOf: URL(fileURLWithPath: file), encoding: .utf8)
                print("\(counter.count(in: text))\t\(file)")
            }
            return
        }
        guard let document else {
            throw ValidationError("Provide a document or use --count-tokens <file>.")
        }
        let pdfURL = URL(fileURLWithPath: document)
        let followUp = try self.followUp.map {
            try OCRFollowUp(documentAt: pdfURL, imageAt: URL(fileURLWithPath: $0))
        }

        if let dumpPages {
            let written = try OCRDocument(url: pdfURL).dumpPages(to: URL(fileURLWithPath: dumpPages))
            FileHandle.standardError.write(
                Data("[ocrduet] dumped \(written.count) page(s) to \(dumpPages)\n".utf8))
        }

        if let textFile {
            try await runTextProbe(fileAt: URL(fileURLWithPath: textFile))
            return
        }
        if fused {
            try await runOne(model ?? .unlimited, pdfURL: pdfURL)
            return
        }
        // The gate this repo exists for: --check with no explicit --model runs both
        // packs, and only both matching their expected outputs exits 0.
        let kinds: [OCRModelKind] = model.map { [$0] } ?? (check ? OCRModelKind.demoModels : [.deepseek])
        for kind in kinds {
            try await runOne(kind, pdfURL: pdfURL, followUp: followUp)
        }
    }

    /// Loads a pack, narrating resolution on stderr. A first run with no local
    /// pack downloads several GB, so say what is being fetched before it starts
    /// and report progress while it runs.
    private func loadPipeline(
        _ kind: OCRModelKind
    ) async throws -> (pipeline: OCRPipeline, downloaded: Bool) {
        let reporter = DownloadReporter()
        let pipeline = try await OCRPipeline.load(
            kind, directory: explicitModelDirectory, ignoringLocalPacks: fromHub
        ) { event in
            let stderr = FileHandle.standardError
            switch event {
            case .usingLocalPack(let url):
                stderr.write(Data("[ocrduet] using local pack \(url.path)\n".utf8))
            case .usingCachedSnapshot(let id, let directory):
                stderr.write(
                    Data("[ocrduet] using cached \(id) from \(directory.path)\n".utf8))
            case .downloading(let id, let size, let cache):
                reporter.noteFetch()
                stderr.write(
                    Data(
                        ("[ocrduet] no local pack for \(kind.displayName) — downloading \(id) "
                            + "from the Hugging Face Hub (\(size)) into \(cache.path)\n").utf8))
            case .downloadProgress(let fraction, let total):
                if let line = reporter.line(for: fraction, total: total) {
                    stderr.write(Data(line.utf8))
                }
            }
        }
        return (pipeline, reporter.didDownload)
    }

    private func runTextProbe(fileAt url: URL) async throws {
        let stderr = FileHandle.standardError
        let text = try String(contentsOf: url, encoding: .utf8)
        let (pipeline, _) = try await loadPipeline(model ?? .unlimited)
        let stream = pipeline.probeText(prompt: text, maxTokens: maxTokens ?? 40) { tokens in
            stderr.write(Data("[ocrduet] probe promptTokens=\(tokens)\n".utf8))
        }
        for try await chunk in stream {
            FileHandle.standardOutput.write(Data(chunk.utf8))
        }
        FileHandle.standardOutput.write(Data("\n".utf8))
    }

    private func runOne(
        _ kind: OCRModelKind, pdfURL: URL, followUp: OCRFollowUp? = nil
    ) async throws {
        let stderr = FileHandle.standardError

        let loadStart = Date()
        let (pipeline, downloaded) = try await loadPipeline(kind)
        // A first run spends nearly all of this fetching weights; saying "loaded"
        // for an hour-long download reads as a lie.
        let what = downloaded ? "downloaded + loaded" : "loaded"
        stderr.write(
            Data(
                "[ocrduet] \(what) \(kind.displayName) in \(String(format: "%.1f", -loadStart.timeIntervalSinceNow))s\n"
                    .utf8))

        let generateStart = Date()
        var output = ""
        // --prompt overrides the authors' preset, the fused selector, or the
        // model's registered default, depending on the selected mode.
        let eval = authorsEval ? try await pipeline.authorsEval(mode: mode, prompt: prompt) : nil
        let effectivePrompt = eval?.settings.prompt ?? prompt
            ?? (fused ? kind.fusedSettings?.prompt : nil) ?? kind.registeredDefaultPrompt
        stderr.write(Data("[ocrduet] prompt \"\(effectivePrompt)\"\n".utf8))
        let outputDirectory = outDir.map { URL(fileURLWithPath: $0) }
        if let eval {
            try reportAuthorsEval(eval.settings, outputDirectory: outputDirectory)
        }
        let stats = statsFile.map { _ in OCRGenerationStats() }
        let stream: AsyncThrowingStream<String, Error>
        if let followUp {
            stream = pipeline.transcribeFollowUp(
                followUp, mode: mode, prompt: effectivePrompt, maxTokens: maxTokens ?? 8192,
                requireCacheReuse: check, stats: stats)
        } else if let outputDirectory {
            let pages = pipeline.transcribePages(
                documentAt: pdfURL, mode: mode, prompt: effectivePrompt,
                maxTokens: maxTokens ?? 8192, outputDirectory: outputDirectory, authorsEval: eval
            ) { stem in
                stderr.write(Data("[ocrduet] skip \(stem)\n".utf8))
            }
            stream = OCRPipeline.flattenPages(pages)
        } else if fused {
            stream = pipeline.transcribeFused(
                documentAt: pdfURL, prompt: effectivePrompt, maxTokens: maxTokens,
                chunkPages: chunkPages, stats: stats)
        } else {
            stream = pipeline.transcribe(
                documentAt: pdfURL, mode: mode, prompt: effectivePrompt,
                maxTokens: maxTokens ?? 8192, authorsEval: eval, stats: stats)
        }
        for try await chunk in stream {
            output += chunk
            FileHandle.standardOutput.write(Data(chunk.utf8))
        }
        FileHandle.standardOutput.write(Data("\n".utf8))
        stderr.write(
            Data(
                "[ocrduet] generated \(output.count) characters in \(String(format: "%.1f", -generateStart.timeIntervalSinceNow))s\n"
                    .utf8))

        if requireDetections {
            let boxes = OCRPipeline.detectionCount(in: output)
            stderr.write(Data("[ocrduet] detections \(boxes)\n".utf8))
            if boxes == 0 {
                stderr.write(
                    Data(
                        "[ocrduet] check FAIL: --require-detections and the parser found no [[x1, y1, x2, y2]] box\n"
                            .utf8))
                throw ExitCode(1)
            }
        }
        if check {
            try runCheck(model: kind, output: output, pdfURL: pdfURL)
        }
        if let statsFile, let stats {
            try stats.json().write(to: URL(fileURLWithPath: statsFile), options: .atomic)
        }
    }

    private func reportAuthorsEval(
        _ settings: OCRAuthorsEval.Settings, outputDirectory: URL?
    ) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        let json = try encoder.encode(settings)
        FileHandle.standardError.write(
            Data("[ocrduet] authors-eval \(String(decoding: json, as: UTF8.self))\n".utf8))
        guard let outputDirectory else { return }

        let files = FileManager.default
        try files.createDirectory(at: outputDirectory, withIntermediateDirectories: true)
        let destination = outputDirectory.appending(path: "settings.json")
        if !files.fileExists(atPath: destination.path) {
            let hasPages = try files.contentsOfDirectory(atPath: outputDirectory.path)
                .contains { $0.hasSuffix(".md") }
            if hasPages && !files.fileExists(atPath: destination.path) {
                throw ValidationError("Existing page output has no settings.json in \(outputDirectory.path). Move the old run before starting another.")
            }
            let temporary = outputDirectory.appending(path: ".settings-\(UUID().uuidString).tmp")
            defer { try? files.removeItem(at: temporary) }
            try (json + Data([0x0A])).write(to: temporary)
            // Publish complete metadata before any page. Concurrent runs must agree on it.
            if renamex_np(temporary.path, destination.path, UInt32(RENAME_EXCL)) != 0 {
                let code = errno
                guard code == EEXIST else { throw POSIXError(POSIXErrorCode(rawValue: code) ?? .EIO) }
            }
        }
        let previous = try JSONDecoder().decode(
            OCRAuthorsEval.Settings.self, from: Data(contentsOf: destination))
        guard previous == settings else {
            throw ValidationError("Evaluation settings differ from \(destination.path). Move the old run before starting another.")
        }
    }

    private func runCheck(model: OCRModelKind, output: String, pdfURL: URL) throws {
        let variant = fused ? "\(model.rawValue)-fused" : model.rawValue
        let expectedURL =
            try expected.map { URL(fileURLWithPath: $0) }
            ?? pdfURL
                .deletingLastPathComponent()
                .appending(path: "expected")
                .appending(path: OCRDocument(url: pdfURL).stem)
                .appendingPathExtension("\(variant).txt")
        let expectedText = try String(contentsOf: expectedURL, encoding: .utf8)

        let outcome = OCRCheck.compare(output: output, expectedFile: expectedText)
        if outcome.passed {
            FileHandle.standardError.write(
                Data("[ocrduet] check PASS against \(expectedURL.path)\n".utf8))
        } else {
            FileHandle.standardError.write(
                Data(
                    """
                    [ocrduet] check FAIL against \(expectedURL.path)
                    [ocrduet] expected \(outcome.expectedCount) characters, got \(outcome.actualCount)
                    [ocrduet] first divergence at character \(outcome.firstDivergence)

                    """.utf8))
            throw ExitCode(1)
        }
    }
}

/// Throttles download progress to one line per 2% so a multi-GB fetch reports
/// movement without scrolling the terminal. The downloader samples progress from
/// its own task, so this is called concurrently.
private final class DownloadReporter: @unchecked Sendable {
    private static let step = 2
    private let lock = NSLock()
    /// Starts one step below zero so the first tick prints immediately.
    private var lastReported = -step
    private var fetching = false

    /// True once the loader announced a fetch — a load that downloaded weights. A
    /// cached snapshot still reports progress (0% then 100% in the same instant), so
    /// progress alone does not count as a download.
    var didDownload: Bool { lock.withLock { fetching } }

    func noteFetch() { lock.withLock { fetching = true } }

    func line(for fraction: Double, total: Int64) -> String? {
        let percent = Int((fraction * 100).rounded(.down))
        return lock.withLock {
            guard fetching else { return nil }
            guard percent >= lastReported + Self.step else { return nil }
            lastReported = percent
            guard total > 0 else { return "[ocrduet] download \(percent)%\n" }
            let completed = Int64(fraction * Double(total))
            return "[ocrduet] download \(percent)% (\(gb(completed)) of \(gb(total)))\n"
        }
    }

    private func gb(_ bytes: Int64) -> String {
        String(format: "%.2f GB", Double(bytes) / 1_000_000_000)
    }
}
