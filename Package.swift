// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "ocr-duet",
    platforms: [
        .macOS(.v14)
    ],
    dependencies: [
        // The PR #473 branch, held at an exact revision rather than `branch:` while the
        // PR is under review. A branch pin lets any `swift package update` re-resolve to
        // whatever the branch head is that day, silently changing the port the gate
        // diffs against — and this repo exists to say which port produced which output.
        // 2821e99 is the head of the fork branch PR 473 is open from. Move it deliberately, then
        // re-run ./scripts/gate.sh. Switch between the fork, a local checkout and
        // upstream with scripts/use-dependency.sh; see the CLAUDE.md hard invariant
        // before changing this line by hand.
        .package(
            url: "https://github.com/jyauxi/mlx-swift-lm",
            revision: "2821e9972b08cfd6e216ae3a7891c141fe70efe4"),
        // Tokenizer implementation: mlx-swift-lm 3.x abstracts tokenization behind
        // MLXLMCommon.TokenizerLoader; the concrete loader comes from swift-transformers
        // (same floor as the branch's IntegrationTesting project).
        .package(url: "https://github.com/huggingface/swift-transformers", from: "1.3.0"),
        // Hub downloads for the no-local-pack path: the concrete Downloader behind
        // MLXLMCommon.Downloader, same reason as the tokenizer above. Already in the
        // graph via swift-transformers; named here so OCRCore can use the product.
        .package(url: "https://github.com/huggingface/swift-huggingface", from: "0.10.0"),
        .package(url: "https://github.com/apple/swift-argument-parser", from: "1.3.0"),
    ],
    targets: [
        .target(
            name: "OCRCore",
            dependencies: [
                .product(name: "MLXVLM", package: "mlx-swift-lm"),
                .product(name: "MLXLMCommon", package: "mlx-swift-lm"),
                .product(name: "Tokenizers", package: "swift-transformers"),
                .product(name: "HuggingFace", package: "swift-huggingface"),
            ]
        ),
        .executableTarget(
            name: "ocrduet",
            dependencies: [
                "OCRCore",
                .product(name: "ArgumentParser", package: "swift-argument-parser"),
            ]
        ),
        .executableTarget(
            name: "OCRDuetApp",
            dependencies: ["OCRCore"]
        ),
        // Non-tensor logic only: SwiftPM's test bundle carries no MLX metallib, so any
        // tensor evaluation traps here. Model runs are scripts/gate.sh's job.
        .testTarget(
            name: "OCRCoreTests",
            dependencies: ["OCRCore"]
        ),
        // The CLI's flag rules (`validate()`), parsed without running a model.
        .testTarget(
            name: "OCRDuetCommandTests",
            dependencies: ["ocrduet"]
        ),
    ]
)
