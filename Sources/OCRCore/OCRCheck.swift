// OCRCheck.swift
// ocr-duet
//
// The byte-exact comparison behind `ocrduet --check`: a live generation against a
// blessed expected file. It lives here, not in the CLI, so its rules are unit-tested.

import Foundation

public enum OCRCheck {
    /// The result of comparing one generation with its expected file.
    public struct Outcome: Equatable, Sendable {
        public let passed: Bool
        /// Characters in the expected text, after its header and trailing newlines go.
        public let expectedCount: Int
        /// Characters in the generation, after its trailing newlines go.
        public let actualCount: Int
        /// Character offset of the first difference; the shorter length when one text is a
        /// prefix of the other.
        public let firstDivergence: Int
    }

    /// Compares `output` with the contents of an expected file.
    ///
    /// Trailing-newline-insensitive on both sides (the capture redirection appends one), and
    /// the expected file's leading `#|` annotation lines are not part of the comparison.
    public static func compare(output: String, expectedFile: String) -> Outcome {
        let got = output.trimmingTrailingNewlines()
        let want = strippingAnnotations(expectedFile).trimmingTrailingNewlines()
        return Outcome(
            passed: got == want, expectedCount: want.count, actualCount: got.count,
            firstDivergence: got.firstDivergence(from: want))
    }

    /// Drops a leading run of `#|` annotation lines from an expected file.
    ///
    /// Expected files are verbatim model output, and Unlimited-OCR's output opens with a
    /// line that is not on the page (docs/model-notes.md). Blessing that as ground truth
    /// with no explanation misleads anyone who opens the file first, so the files carry a
    /// short `#|` header saying what they are. Only the leading run is stripped, so a
    /// `#|` the model emits anywhere in the body still counts against the byte-exact diff.
    public static func strippingAnnotations(_ text: String) -> String {
        var lines = text.split(separator: "\n", omittingEmptySubsequences: false)
        let header = lines.prefix { $0.hasPrefix("#|") }.count
        guard header > 0 else { return text }
        lines.removeFirst(header)
        return lines.joined(separator: "\n")
    }
}

extension String {
    fileprivate func trimmingTrailingNewlines() -> String {
        var s = Substring(self)
        while s.last == "\n" || s.last == "\r" { s.removeLast() }
        return String(s)
    }

    fileprivate func firstDivergence(from other: String) -> Int {
        for (offset, pair) in zip(self, other).enumerated() where pair.0 != pair.1 {
            return offset
        }
        return Swift.min(count, other.count)
    }
}
