import Darwin
import Foundation

public enum OCRPageEvent: Sendable, Equatable {
    case pageStarted(pageIndex: Int)
    case chunk(pageIndex: Int, text: String)
    case pageEnded(pageIndex: Int)
}

extension OCRDocument {
    /// The image filename without its extension, or a numbered stem for a rendered PDF page.
    public func pageStem(at index: Int) throws -> String {
        switch self {
        case .pdf:
            guard (0 ..< pageCount).contains(index) else { throw OCRError.pageRenderFailed(index) }
            return "\(stem)-page-\(index + 1)"
        case .image:
            guard index == 0 else { throw OCRError.pageRenderFailed(index) }
            return stem
        case .imageDirectory(_, let pages):
            guard pages.indices.contains(index) else { throw OCRError.pageRenderFailed(index) }
            return pages[index].deletingPathExtension().lastPathComponent
        }
    }
}

extension OCRPipeline {
    /// Converts page events to the usual text stream with one separator between pages.
    public static func flattenPages(
        _ pages: AsyncThrowingStream<OCRPageEvent, Error>
    ) -> AsyncThrowingStream<String, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    var pageNumber = 0
                    for try await event in pages {
                        try Task.checkCancellation()
                        switch event {
                        case .pageStarted:
                            pageNumber += 1
                            if pageNumber > 1 {
                                continuation.yield(pageSeparator(pageNumber: pageNumber))
                            }
                        case .chunk(_, let text):
                            continuation.yield(text)
                        case .pageEnded:
                            break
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

enum OCRPageOutput {
    static func fileURL(for stem: String, in directory: URL) -> URL {
        directory.appending(path: "\(stem).md")
    }

    static func stream(
        documentAt url: URL,
        pageIndex: Int? = nil,
        outputDirectory: URL? = nil,
        onSkip: @escaping @Sendable (String) -> Void = { _ in },
        generate: @escaping @Sendable (OCRDocument, Int) throws -> AsyncThrowingStream<String, Error>
    ) -> AsyncThrowingStream<OCRPageEvent, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let document = try OCRDocument(url: url)
                    let indices = pageIndex.map { [$0] } ?? Array(0 ..< document.pageCount)
                    guard !indices.isEmpty else { throw OCRError.emptyDocument(url) }
                    if let outputDirectory {
                        try FileManager.default.createDirectory(
                            at: outputDirectory, withIntermediateDirectories: true)
                    }
                    for index in indices {
                        try Task.checkCancellation()
                        continuation.yield(.pageStarted(pageIndex: index))

                        let destination: URL?
                        if let outputDirectory {
                            let stem = try document.pageStem(at: index)
                            let file = fileURL(for: stem, in: outputDirectory)
                            if FileManager.default.fileExists(atPath: file.path) {
                                onSkip(stem)
                                let text = String(decoding: try Data(contentsOf: file), as: UTF8.self)
                                continuation.yield(.chunk(pageIndex: index, text: text))
                                continuation.yield(.pageEnded(pageIndex: index))
                                continue
                            }
                            destination = file
                        } else {
                            destination = nil
                        }

                        var contents = destination.map { _ in Data() }
                        for try await chunk in try generate(document, index) {
                            try Task.checkCancellation()
                            contents?.append(contentsOf: chunk.utf8)
                            continuation.yield(.chunk(pageIndex: index, text: chunk))
                        }
                        try Task.checkCancellation()
                        if let destination, let contents {
                            try publish(contents, to: destination)
                        }
                        continuation.yield(.pageEnded(pageIndex: index))
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    private static func publish(_ contents: Data, to destination: URL) throws {
        let temporary = destination.deletingLastPathComponent()
            .appending(path: ".ocrduet-\(UUID().uuidString).tmp")
        defer { try? FileManager.default.removeItem(at: temporary) }
        try contents.write(to: temporary)
        // Another run may have completed this page while we were generating it.
        if renamex_np(temporary.path, destination.path, UInt32(RENAME_EXCL)) != 0 {
            let code = errno
            guard code == EEXIST else {
                throw POSIXError(POSIXErrorCode(rawValue: code) ?? .EIO)
            }
        }
    }
}
