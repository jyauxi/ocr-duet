// OCRCoreTests.swift
// ocr-duet
//
// The non-tensor rules in OCRCore. Nothing here loads a model: SwiftPM's test bundle has
// no MLX metallib, so tensor work is scripts/gate.sh's job.

import Foundation
import Testing

@testable import OCRCore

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
