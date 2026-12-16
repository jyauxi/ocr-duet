import Foundation
import os

/// Counts completed generation requests in their original order.
public final class OCRGenerationStats: Sendable {
    private struct Chunk: Codable {
        let generatedTokens: Int
        let tokenCap: Int
        let outputBytes: Int
    }

    private struct Record: Encodable {
        let generatedTokens: Int
        let tokenCap: Int
        let chunks: [Chunk]
    }

    private let chunks = OSAllocatedUnfairLock(initialState: [Chunk]())

    public init() {}

    func record(generatedTokens: Int, tokenCap: Int, outputBytes: Int) {
        chunks.withLock {
            $0.append(Chunk(generatedTokens: generatedTokens, tokenCap: tokenCap, outputBytes: outputBytes))
        }
    }

    public func json() throws -> Data {
        let completed = chunks.withLock { $0 }
        let record = Record(
            generatedTokens: completed.reduce(0) { $0 + $1.generatedTokens },
            tokenCap: completed.reduce(0) { $0 + $1.tokenCap },
            chunks: completed)
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return try encoder.encode(record)
    }
}
