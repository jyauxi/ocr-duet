import Foundation
import MLX
import MLXLMCommon
import MLXVLM

/// Resolved settings for a per-page run under the model authors' evaluation rules.
public struct OCRAuthorsEval: Sendable {
    public struct Settings: Codable, Equatable, Sendable {
        public let prompt: String
        public let ngramSize: Int
        public let windowSize: Int
        public let exemptTokenIDs: [Int]
        public let totalLength: Int
        /// Whether the budget applies to generated tokens alone.
        public let generatedOnly: Bool
        /// Maximum local tiles. Base mode uses only the global view.
        public let tileCap: Int
    }

    public let settings: Settings
    let eosTokenID: Int
    let kind: OCRModelKind

    var components: GenerationComponents {
        GenerationComponents(logitProcessorFactory: {
            let repetitionGuard: SlidingWindowNoRepeatNGramProcessor
            switch kind {
            case .unlimited, .unlimited2:
                repetitionGuard = .unlimitedOCRSingleImage()
            case .deepseek, .deepseek2:
                repetitionGuard = SlidingWindowNoRepeatNGramProcessor(
                    ngramSize: settings.ngramSize, windowSize: settings.windowSize,
                    whitelistTokenIds: Set(settings.exemptTokenIDs))
            }
            return ChainedLogitProcessor(processors: [
                repetitionGuard,
                TotalLengthStop(
                    limit: settings.totalLength, eosTokenID: eosTokenID,
                    generatedOnly: settings.generatedOnly),
            ])
        })
    }
}

extension OCRAuthorsEval.Settings {
    public init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        self.init(
            prompt: try values.decode(String.self, forKey: .prompt),
            ngramSize: try values.decode(Int.self, forKey: .ngramSize),
            windowSize: try values.decode(Int.self, forKey: .windowSize),
            exemptTokenIDs: try values.decode([Int].self, forKey: .exemptTokenIDs),
            totalLength: try values.decode(Int.self, forKey: .totalLength),
            generatedOnly: try values.decodeIfPresent(Bool.self, forKey: .generatedOnly) ?? false,
            tileCap: try values.decode(Int.self, forKey: .tileCap))
    }
}

extension OCRModelKind {
    func authorsEvalSettings(
        mode: OCRMode, prompt: String?, lookupTokenID: (String) -> Int?
    ) throws -> OCRAuthorsEval.Settings {
        switch self {
        case .deepseek, .deepseek2:
            let exemptTokenIDs = try ["<td>", "</td>"].map { token in
                guard let id = lookupTokenID(token) else {
                    throw OCRError.authorsEvalMissingToken(token)
                }
                return id
            }
            return OCRAuthorsEval.Settings(
                prompt: prompt ?? "<|grounding|>Convert the document to markdown.",
                ngramSize: 40, windowSize: 90, exemptTokenIDs: exemptTokenIDs.sorted(),
                totalLength: 8192, generatedOnly: self == .deepseek2,
                tileCap: mode == .gundam ? DeepseekOCRProcessor.ocr2MaxNumTiles : 0)
        case .unlimited, .unlimited2:
            return OCRAuthorsEval.Settings(
                prompt: prompt ?? registeredDefaultPrompt,
                ngramSize: SlidingWindowNoRepeatNGramProcessor.unlimitedOCRNgramSize,
                windowSize: SlidingWindowNoRepeatNGramProcessor.unlimitedOCRSingleImageWindow,
                exemptTokenIDs: [], totalLength: self == .unlimited2 ? 20000 : 32768,
                generatedOnly: self == .unlimited2,
                tileCap: mode == .gundam
                    ? (self == .unlimited2 ? DeepseekOCRProcessor.unlimited2MaxNumTiles
                        : DeepseekOCRProcessor.unlimitedMaxNumTiles)
                    : 0)
        }
    }
}

struct TotalLengthStop: LogitProcessor {
    let limit: Int
    let eosTokenID: Int
    private let generatedOnly: Bool
    private var promptTokens = 0
    private var generatedTokens = 0

    init(limit: Int, eosTokenID: Int, generatedOnly: Bool = false) {
        self.generatedOnly = generatedOnly
        self.limit = limit
        self.eosTokenID = eosTokenID
    }

    static func shouldForceEOS(promptTokens: Int, generatedTokens: Int, limit: Int) -> Bool {
        generatedTokens >= max(0, limit - promptTokens)
    }

    mutating func prompt(_ prompt: MLXArray) {
        promptTokens = generatedOnly ? 0 : prompt.size
        generatedTokens = 0
    }

    func process(logits: MLXArray) -> MLXArray {
        guard Self.shouldForceEOS(
            promptTokens: promptTokens, generatedTokens: generatedTokens, limit: limit
        ) else { return logits }
        // The engine stops on EOS before decoding it. Replace every logit so EOS
        // wins even if the preceding repetition guard masked it.
        let isEOS = MLXArray.arange(logits.dim(-1)) .== eosTokenID
        let forced = which(isEOS, MLXArray(Float(0)), MLXArray(-Float.infinity))
        return broadcast(forced.asType(logits.dtype), to: logits.shape)
    }

    mutating func didSample(token: MLXArray) {
        generatedTokens += 1
    }
}
