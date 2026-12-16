// OCRCoreTests.swift
// ocr-duet
//
// The non-tensor rules in OCRCore. Nothing here loads a model: SwiftPM's test bundle has
// no MLX metallib, so tensor work is scripts/gate.sh's job.

import Foundation
import Hub
import Testing

@testable import OCRCore

@Test func counterEscapesOnlySplitRegexNewlines() {
    let unchanged: [Config] = [
        ["type": "Split", "pattern": ["Regex": #"\s+"#]],
        ["type": "Split", "pattern": ["String": "\n"]],
    ]
    func sequence(_ regex: Config) -> Config {
        let split: Config = ["type": "Split", "pattern": ["Regex": regex]]
        return ["type": "Sequence", "pretokenizers": Config(unchanged + [
            ["type": "Sequence", "pretokenizers": [split]],
        ])]
    }
    #expect(OCRTokenCounter.escapeSplitNewlines(sequence("[\r\n\r]+")) == sequence(#"[\r\n\r]+"#))
}

/// The repository root, found from this file so the tests read the committed fixtures.
private let root = URL(fileURLWithPath: #filePath)
    .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
private let fixtures = root.appending(path: "Fixtures")

/// The directory a source resolves to, compared by path: a URL built from a path string and
/// one appended from a directory URL differ only in a trailing slash.
private func resolvedPath(_ source: OCRModelSource) -> String? {
    guard case .directory(let url) = source else { return nil }
    return url.standardizedFileURL.path
}

private func scratchDirectory() throws -> URL {
    let dir = FileManager.default.temporaryDirectory
        .appending(path: "ocrcore-tests-\(UUID().uuidString)")
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    return dir
}

@Suite struct ModelResolution {
    @Test func localPackSitsUnderTheModelsDirectoryByHubID() {
        let dir = OCRModelKind.unlimited.localPackDirectory(
            environment: ["OCRDUET_MODELS_DIR": "/packs"])
        #expect(dir.path == "/packs/mlx-community/Unlimited-OCR-6bit")
    }

    @Test func emptyModelsDirectoryFallsBackToHomeModels() {
        let dir = OCRModelKind.deepseek.localPackDirectory(environment: ["OCRDUET_MODELS_DIR": ""])
        let home = FileManager.default.homeDirectoryForCurrentUser
        #expect(dir.path == home.appending(path: "models/mlx-community/DeepSeek-OCR-4bit").path)
    }

    @Test func explicitDirectoryWinsOverEverything() throws {
        let dir = try scratchDirectory()
        defer { try? FileManager.default.removeItem(at: dir) }
        let source = try OCRModelKind.deepseek.resolveSource(
            explicitDirectory: dir,
            environment: ["OCRDUET_DEEPSEEK_PATH": "/elsewhere", "OCRDUET_MODELS_DIR": "/packs"])
        #expect(resolvedPath(source) == dir.standardizedFileURL.path)
    }

    @Test func missingExplicitDirectoryFailsInsteadOfDownloading() {
        #expect(throws: OCRError.self) {
            try OCRModelKind.deepseek.resolveSource(
                explicitDirectory: URL(fileURLWithPath: "/no/such/pack"), environment: [:])
        }
    }

    @Test func environmentOverrideComesNext() throws {
        let dir = try scratchDirectory()
        defer { try? FileManager.default.removeItem(at: dir) }
        let source = try OCRModelKind.unlimited.resolveSource(
            environment: ["OCRDUET_UNLIMITED_PATH": dir.path, "OCRDUET_MODELS_DIR": "/packs"])
        #expect(resolvedPath(source) == dir.standardizedFileURL.path)
    }

    @Test func missingEnvironmentOverrideFails() {
        #expect(throws: OCRError.self) {
            try OCRModelKind.unlimited.resolveSource(
                environment: ["OCRDUET_UNLIMITED_PATH": "/no/such/pack"])
        }
    }

    @Test func localPackComesBeforeTheHub() throws {
        let packs = try scratchDirectory()
        defer { try? FileManager.default.removeItem(at: packs) }
        let pack = packs.appending(path: OCRModelKind.deepseek.hubID)
        try FileManager.default.createDirectory(at: pack, withIntermediateDirectories: true)
        let source = try OCRModelKind.deepseek.resolveSource(
            environment: ["OCRDUET_MODELS_DIR": packs.path])
        #expect(resolvedPath(source) == pack.standardizedFileURL.path)
    }

    @Test func noLocalPackMeansTheHubByID() throws {
        let packs = try scratchDirectory()
        defer { try? FileManager.default.removeItem(at: packs) }
        let source = try OCRModelKind.unlimited.resolveSource(
            environment: ["OCRDUET_MODELS_DIR": packs.path])
        #expect(source == .hub(id: "mlx-community/Unlimited-OCR-6bit"))
    }

    @Test func ignoringLocalPacksGoesStraightToTheHub() throws {
        let source = try OCRModelKind.deepseek.resolveSource(
            explicitDirectory: URL(fileURLWithPath: "/no/such/pack"), ignoringLocalPacks: true)
        #expect(source == .hub(id: "mlx-community/DeepSeek-OCR-4bit"))
    }
}

@Suite struct Prompts {
    @Test func eachModelUsesTheSelectorItsRegistryEntryDeclares() {
        #expect(OCRModelKind.deepseek.registeredDefaultPrompt == "Free OCR.")
        #expect(OCRModelKind.unlimited.registeredDefaultPrompt == "document parsing.")
    }

    @Test func deepseekLooksUpTheRegisteredQuantizationNotThePackItRuns() {
        #expect(OCRModelKind.deepseek.hubID != OCRModelKind.deepseek.registryID)
        #expect(OCRModelKind.deepseek.registryID == "mlx-community/DeepSeek-OCR-5bit")
    }
}

@Suite struct OutputMarkers {
    @Test func detectionCountUsesThePortsGroundingParser() {
        let grounded = "<|ref|>title<|/ref|><|det|>[[10, 20, 30, 40]]<|/det|>\n"
            + "<|ref|>table<|/ref|><|det|>[[1, 2, 3, 4]]<|/det|>"
        #expect(OCRPipeline.detectionCount(in: grounded) == 2)
        #expect(OCRPipeline.detectionCount(in: "plain text, no boxes") == 0)
    }

    @Test func pageSeparatorNamesThePage() {
        #expect(OCRPipeline.pageSeparator(pageNumber: 3) == "\n\n----- page 3 -----\n\n")
    }
}

@Suite struct Documents {
    @Test func aPDFIsReadAsItsPages() throws {
        let doc = try OCRDocument(url: fixtures.appending(path: "multipage.pdf"))
        guard case .pdf = doc else { Issue.record("expected .pdf, got \(doc)"); return }
        #expect(doc.stem == "multipage")
        #expect(doc.pageCount == OCRPipeline.pageCount(of: doc.url))
        #expect(doc.pageCount > 1)
        let page = try doc.renderPage(at: 0)
        #expect(page.width > 1024)
    }

    @Test func anImageFileIsOnePage() throws {
        let doc = try OCRDocument(url: fixtures.appending(path: "gold/invoice-acme.png"))
        guard case .image = doc else { Issue.record("expected .image, got \(doc)"); return }
        #expect(doc.pageCount == 1)
        #expect(doc.stem == "invoice-acme")
        #expect(throws: OCRError.self) { try doc.pageInput(at: 1) }
    }

    @Test func aDirectoryIsItsImagesInNameOrder() throws {
        let dir = fixtures.appending(path: "gold/multipage-demo")
        let doc = try OCRDocument(url: dir)
        guard case .imageDirectory(_, let pages) = doc else {
            Issue.record("expected .imageDirectory, got \(doc)"); return
        }
        #expect(pages.map(\.lastPathComponent) == ["page-01.png", "page-02.png", "page-03.png"])
        #expect(doc.stem == "multipage-demo")
    }

    @Test func aDirectoryWithNoImagesIsEmpty() throws {
        let dir = try scratchDirectory()
        defer { try? FileManager.default.removeItem(at: dir) }
        try Data("x".utf8).write(to: dir.appending(path: "notes.txt"))
        #expect(throws: OCRError.self) { try OCRDocument(url: dir) }
    }

    @Test func aMissingPathIsAnError() {
        #expect(throws: OCRError.self) {
            try OCRDocument(url: URL(fileURLWithPath: "/no/such/file.pdf"))
        }
    }
}

@Suite struct PageOutput {
    @Test("page boundaries from the per-page form on a stubbed generator")
    func pageBoundariesFromStubbedGenerator() async throws {
        let pages = OCRPageOutput.stream(
            documentAt: fixtures.appending(path: "gold/multipage-demo")
        ) { _, index in
            AsyncThrowingStream { continuation in
                if index != 1 {
                    continuation.yield("page ")
                    continuation.yield("\(index + 1)")
                }
                continuation.finish()
            }
        }
        var chunks: [String] = []
        for try await chunk in OCRPipeline.flattenPages(pages) {
            chunks.append(chunk)
        }
        #expect(chunks == [
            "page ", "1", "\n\n----- page 2 -----\n\n", "\n\n----- page 3 -----\n\n",
            "page ", "3",
        ])
    }

    @Test func outputNamesUseTheImageStemsInPageOrder() throws {
        let document = try OCRDocument(url: fixtures.appending(path: "gold/multipage-demo"))
        let directory = URL(fileURLWithPath: "/output")
        let paths = try (0 ..< document.pageCount).map { index in
            OCRPageOutput.fileURL(for: try document.pageStem(at: index), in: directory).path
        }
        #expect(paths == ["/output/page-01.md", "/output/page-02.md", "/output/page-03.md"])
    }

    @Test func existingPageIsReplayedWithoutGenerating() async throws {
        let directory = try scratchDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let file = directory.appending(path: "invoice-acme.md")
        try Data("saved page".utf8).write(to: file)
        try await confirmation("Reported the skipped page") { skipped in
            let pages = OCRPageOutput.stream(
                documentAt: fixtures.appending(path: "gold/invoice-acme.png"),
                outputDirectory: directory,
                onSkip: { stem in
                    #expect(stem == "invoice-acme")
                    skipped()
                }
            ) { _, _ in
                Issue.record("Generated a page with an existing output file")
                return AsyncThrowingStream { $0.finish() }
            }
            var events: [OCRPageEvent] = []
            for try await event in pages {
                events.append(event)
            }
            #expect(events == [
                .pageStarted(pageIndex: 0), .chunk(pageIndex: 0, text: "saved page"),
                .pageEnded(pageIndex: 0),
            ])
        }
        #expect(try String(contentsOf: file, encoding: .utf8) == "saved page")
    }

    @Test func pageFileAppearsOnlyWhenThePageEnds() async throws {
        let directory = try scratchDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let file = directory.appending(path: "invoice-acme.md")
        let (chunks, generator) = AsyncThrowingStream<String, Error>.makeStream()
        let pages = OCRPageOutput.stream(
            documentAt: fixtures.appending(path: "gold/invoice-acme.png"), outputDirectory: directory
        ) { _, _ in chunks }
        var events = pages.makeAsyncIterator()
        #expect(try await events.next() == .pageStarted(pageIndex: 0))
        generator.yield("first ")
        #expect(try await events.next() == .chunk(pageIndex: 0, text: "first "))
        #expect(!FileManager.default.fileExists(atPath: file.path))
        generator.yield("second")
        generator.finish()
        #expect(try await events.next() == .chunk(pageIndex: 0, text: "second"))
        #expect(try await events.next() == .pageEnded(pageIndex: 0))
        #expect(try String(contentsOf: file, encoding: .utf8) == "first second")
        #expect(try FileManager.default.contentsOfDirectory(atPath: directory.path) == ["invoice-acme.md"])
        #expect(try await events.next() == nil)
    }
}

@Suite struct Check {
    @Test func headerLinesAndTrailingNewlinesAreNotCompared() {
        let expected = "#| Command: ocrduet x\n#| Blessed output\nline one\nline two\n"
        let outcome = OCRCheck.compare(output: "line one\nline two\n\n", expectedFile: expected)
        #expect(outcome.passed)
        #expect(outcome.expectedCount == "line one\nline two".count)
    }

    @Test func onlyTheLeadingHeaderIsStripped() {
        let expected = "#| header\nbody\n#| model text\n"
        #expect(OCRCheck.strippingAnnotations(expected) == "body\n#| model text\n")
        #expect(OCRCheck.compare(output: "body", expectedFile: expected).passed == false)
    }

    @Test func aDifferenceReportsItsFirstCharacter() {
        let outcome = OCRCheck.compare(output: "abcXef", expectedFile: "abcdef\n")
        #expect(outcome.passed == false)
        #expect(outcome.firstDivergence == 3)
        #expect(outcome.actualCount == 6 && outcome.expectedCount == 6)
    }

    @Test func aTruncatedOutputDivergesWhereItEnds() {
        let outcome = OCRCheck.compare(output: "abc", expectedFile: "abcdef")
        #expect(outcome.passed == false)
        #expect(outcome.firstDivergence == 3)
    }
}

@Suite struct AuthorsEval {
    @Test func deepSeekSettingsResolveExemptionsAndCapGundamTiles() throws {
        let ids = ["<td>": 91, "</td>": 52]
        let settings = try OCRModelKind.deepseek.authorsEvalSettings(mode: .gundam, prompt: nil) {
            ids[$0]
        }
        #expect(settings.prompt == "<|grounding|>Convert the document to markdown.")
        #expect(settings.ngramSize == 40)
        #expect(settings.windowSize == 90)
        #expect(settings.exemptTokenIDs == [52, 91])
        #expect(settings.totalLength == 8192)
        #expect(settings.tileCap == 6)

        let base = try OCRModelKind.deepseek.authorsEvalSettings(mode: .base, prompt: "override") {
            ids[$0]
        }
        #expect(base.prompt == "override")
        #expect(base.tileCap == 0)
    }

    @Test func unlimitedSettingsUseTheSingleImageGuardAndPackTileCap() throws {
        let settings = try OCRModelKind.unlimited.authorsEvalSettings(mode: .gundam, prompt: nil) { _ in
            Issue.record("Unlimited should not look up exempt tokens")
            return nil
        }
        #expect(settings.prompt == "document parsing.")
        #expect(settings.ngramSize == 35)
        #expect(settings.windowSize == 128)
        #expect(settings.exemptTokenIDs.isEmpty)
        #expect(settings.totalLength == 32768)
        #expect(settings.tileCap == 32)
    }

    @Test func legacySettingsDecodeAsPromptInclusive() throws {
        let data = Data(
            #"{"prompt":"document parsing.","ngramSize":35,"windowSize":128,"exemptTokenIDs":[],"totalLength":32768,"tileCap":32}"#
                .utf8)
        let stored = try JSONDecoder().decode(OCRAuthorsEval.Settings.self, from: data)
        let current = try OCRModelKind.unlimited.authorsEvalSettings(mode: .gundam, prompt: nil) {
            _ in nil
        }
        #expect(stored == current)
    }

    @Test func ocr2SettingsUseTheirOwnOutputBudgetsAndTileCaps() throws {
        let deepseek = try OCRModelKind.deepseek2.authorsEvalSettings(mode: .gundam, prompt: nil) {
            $0 == "<td>" ? 128821 : 128822
        }
        #expect(deepseek.prompt == "<|grounding|>Convert the document to markdown.")
        #expect(deepseek.totalLength == 8192)
        #expect(deepseek.generatedOnly)
        #expect(deepseek.exemptTokenIDs == [128821, 128822])
        #expect(deepseek.tileCap == 6)

        let unlimited = try OCRModelKind.unlimited2.authorsEvalSettings(mode: .gundam, prompt: nil) {
            _ in nil
        }
        #expect(unlimited.prompt == "Multi page parsing.")
        #expect(unlimited.totalLength == 20000)
        #expect(unlimited.generatedOnly)
        #expect(unlimited.ngramSize == 35 && unlimited.windowSize == 128)
        #expect(unlimited.tileCap == 16)
    }

    @Test(arguments: ["<td>", "</td>"])
    func aMissingDeepSeekExemptionNamesTheToken(_ missing: String) {
        do {
            _ = try OCRModelKind.deepseek.authorsEvalSettings(mode: .gundam, prompt: nil) {
                $0 == missing ? nil : 10
            }
            Issue.record("Missing token \(missing) did not fail")
        } catch OCRError.authorsEvalMissingToken(let token) {
            #expect(token == missing)
        } catch {
            Issue.record("Unexpected error: \(error)")
        }
    }

    @Test(arguments: [8192, 32768])
    func forcesEOSWhenThePromptAndGeneratedTokensReachTheLimit(_ limit: Int) {
        let prompt = 795
        let budget = limit - prompt
        #expect(!TotalLengthStop.shouldForceEOS(promptTokens: prompt, generatedTokens: budget - 1, limit: limit))
        #expect(TotalLengthStop.shouldForceEOS(promptTokens: prompt, generatedTokens: budget, limit: limit))
        #expect(TotalLengthStop.shouldForceEOS(promptTokens: limit, generatedTokens: 0, limit: limit))
        #expect(TotalLengthStop.shouldForceEOS(promptTokens: limit + 1, generatedTokens: 0, limit: limit))
    }
}

@Test func unlimitedFusedSettingsKeepTheOriginalRecipe() throws {
    let settings = try #require(OCRModelKind.unlimited.fusedSettings)
    #expect(settings.chunkPages == 28)
    #expect(settings.maxTokens == 32768)
    #expect(settings.repetitionGuard?.ngramSize == 35)
    #expect(settings.repetitionGuard?.windowSize == 1024)
    #expect(settings.prompt == "Multi page parsing.")
    #expect(settings.mode == .base)
    #expect(settings.temperature == 0)
}

@Test func unlimited2FusedSettingsFollowThePackCard() throws {
    let settings = try #require(OCRModelKind.unlimited2.fusedSettings)
    #expect(settings.chunkPages == nil)
    #expect(settings.maxTokens == 16384)
    #expect(settings.repetitionGuard == nil)
    #expect(settings.prompt == "Multi page parsing.")
    #expect(settings.mode == .base)
    #expect(settings.temperature == 0)
    #expect(OCRModelKind.deepseek.fusedSettings == nil)
    #expect(OCRModelKind.deepseek2.fusedSettings == nil)
}

@Test func followUpBuildsTwoUserTurnsWithTheSamePrompt() throws {
    let first = fixtures.appending(path: "gold/invoice-acme.png")
    let second = fixtures.appending(path: "gold/table-quarterly.png")
    let followUp = try OCRFollowUp(documentAt: first, imageAt: second)
    let turns = followUp.turns(prompt: "Free OCR.")
    #expect(turns.map(\.prompt) == ["Free OCR.", "Free OCR."])
    #expect(turns.map(\.document) == [.image(first), .image(second)])
}

@Test func followUpCheckRequiresCachedPromptTokens() throws {
    #expect(throws: OCRError.self) {
        try OCRFollowUp.requireCacheReuse(cachedPromptTokens: 0)
    }
    #expect(throws: OCRError.self) {
        try OCRFollowUp.requireCacheReuse(cachedPromptTokens: nil)
    }
    try OCRFollowUp.requireCacheReuse(cachedPromptTokens: 1)
}

@Test func statsRecordSumsGenerationChunks() throws {
    let stats = OCRGenerationStats()
    stats.record(generatedTokens: 12, tokenCap: 16, outputBytes: 20)
    stats.record(generatedTokens: 16, tokenCap: 16, outputBytes: 30)
    let record = try #require(JSONSerialization.jsonObject(with: stats.json()) as? [String: Any])
    #expect(record["generated_tokens"] as? Int == 28)
    #expect(record["token_cap"] as? Int == 32)
    #expect(record["chunks"] as? [[String: Int]] == [
        ["generated_tokens": 12, "token_cap": 16, "output_bytes": 20],
        ["generated_tokens": 16, "token_cap": 16, "output_bytes": 30],
    ])
}
