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
            case .unlimited:
                repetitionGuard = .unlimitedOCRSingleImage()
            case .deepseek:
                repetitionGuard = SlidingWindowNoRepeatNGramProcessor(
                    ngramSize: settings.ngramSize, windowSize: settings.windowSize,
                    whitelistTokenIds: Set(settings.exemptTokenIDs))
            }
            return ChainedLogitProcessor(processors: [
                repetitionGuard,
                TotalLengthStop(limit: settings.totalLength, eosTokenID: eosTokenID),
            ])
        })
    }
}

extension OCRModelKind {
    func authorsEvalSettings(
        mode: OCRMode, prompt: String?, lookupTokenID: (String) -> Int?
    ) throws -> OCRAuthorsEval.Settings {
        switch self {
        case .deepseek:
            let exemptTokenIDs = try ["<td>", "</td>"].map { token in
                guard let id = lookupTokenID(token) else {
                    throw OCRError.authorsEvalMissingToken(token)
                }
                return id
            }
            return OCRAuthorsEval.Settings(
                prompt: prompt ?? "<|grounding|>Convert the document to markdown.",
                ngramSize: 40, windowSize: 90, exemptTokenIDs: exemptTokenIDs.sorted(),
                totalLength: 8192, tileCap: mode == .gundam ? 6 : 0)
        case .unlimited:
            return OCRAuthorsEval.Settings(
                prompt: prompt ?? OCRPipeline.documentParsingPrompt,
                ngramSize: SlidingWindowNoRepeatNGramProcessor.unlimitedOCRNgramSize,
                windowSize: SlidingWindowNoRepeatNGramProcessor.unlimitedOCRSingleImageWindow,
                exemptTokenIDs: [], totalLength: 32768,
                tileCap: mode == .gundam ? DeepseekOCRProcessor.unlimitedMaxNumTiles : 0)
        }
    }
}

struct TotalLengthStop: LogitProcessor {
    let limit: Int
    let eosTokenID: Int
    private var promptTokens = 0
    private var generatedTokens = 0

    init(limit: Int, eosTokenID: Int) {
        self.limit = limit
        self.eosTokenID = eosTokenID
    }

    static func shouldForceEOS(promptTokens: Int, generatedTokens: Int, limit: Int) -> Bool {
        generatedTokens >= max(0, limit - promptTokens)
    }

    mutating func prompt(_ prompt: MLXArray) {
        promptTokens = prompt.size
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
