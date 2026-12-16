import Foundation

/// The two user turns of a chat reuse check.
public struct OCRFollowUp: Sendable {
    struct Turn: Sendable {
        let document: OCRDocument
        let prompt: String
    }

    static let separator = "\n\n----- follow-up -----\n\n"

    private let first: OCRDocument
    private let second: OCRDocument

    public init(documentAt document: URL, imageAt image: URL) throws {
        let first = try OCRDocument(url: document)
        switch first {
        case .image:
            break
        case .pdf where first.pageCount == 1:
            break
        default:
            throw OCRError.followUpNeedsSinglePage
        }
        let second = try OCRDocument(url: image)
        guard case .image = second else { throw OCRError.followUpNeedsImage }
        self.first = first
        self.second = second
    }

    func turns(prompt: String) -> [Turn] {
        [Turn(document: first, prompt: prompt), Turn(document: second, prompt: prompt)]
    }

    static func requireCacheReuse(cachedPromptTokens: Int?) throws {
        guard let cachedPromptTokens, cachedPromptTokens > 0 else {
            throw OCRError.followUpCacheNotReused
        }
    }
}
