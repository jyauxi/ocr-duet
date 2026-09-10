// HubDownloader.swift
// ocr-duet
//
// The download half of model resolution: when neither an explicit override nor a
// local pack is present, the pack comes from the Hugging Face Hub through the
// normal mlx-swift-lm path — `VLMModelFactory.loadContainer(from:using:configuration:)`
// with a `MLXLMCommon.Downloader`.
//
// This is the expansion of the branch's `#hubDownloader()` macro
// (Libraries/MLXHuggingFaceMacros/HuggingFaceIntegrationMacros.swift @ 7ee04c6),
// written out by hand for the same reason as TransformersTokenizerLoader: the
// MLXHuggingFace product carries the package's FoundationModelsIntegration trait,
// which drags in MLXFoundationModels and does not compile on the Xcode 27 beta.
//
// Downloads land in the Python-compatible Hugging Face cache — `HF_HUB_CACHE`,
// else `$HF_HOME/hub`, else `~/.cache/huggingface/hub` — so a pack already
// fetched by Python `huggingface_hub` is reused rather than fetched twice.

import Foundation
import HuggingFace
import MLXLMCommon

/// Wraps a `HuggingFace.HubClient` as an `MLXLMCommon.Downloader`.
struct HubDownloader: MLXLMCommon.Downloader {
    /// The cache downloads land in, for reporting before a multi-GB fetch.
    static var cacheDirectory: URL { HuggingFace.HubCache.default.cacheDirectory }

    private let upstream: HuggingFace.HubClient

    init(_ upstream: HuggingFace.HubClient = HuggingFace.HubClient()) {
        self.upstream = upstream
    }

    func download(
        id: String,
        revision: String?,
        matching patterns: [String],
        useLatest: Bool,
        progressHandler: @Sendable @escaping (Foundation.Progress) -> Void
    ) async throws -> URL {
        guard let repoID = HuggingFace.Repo.ID(rawValue: id) else {
            throw OCRError.invalidHubID(id)
        }
        return try await upstream.downloadSnapshot(
            of: repoID,
            revision: revision ?? "main",
            matching: patterns,
            progressHandler: { @MainActor progress in
                progressHandler(progress)
            })
    }
}
