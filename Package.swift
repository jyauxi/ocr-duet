// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "deepseek-ocr-demo",
    platforms: [
        .macOS(.v14)
    ],
    dependencies: [
        // The PR #473 branch of the local fork — committed state, not the working tree.
        // See CLAUDE.md hard invariant before changing this line.
        .package(
            url: "file:///Users/johnauxillos/Developer/mlx-swift-lm",
            branch: "feature/deepseek-unlimited-ocr"),
        // Tokenizer implementation: mlx-swift-lm 3.x abstracts tokenization behind
        // MLXLMCommon.TokenizerLoader; the concrete loader comes from swift-transformers
        // (same floor as the branch's IntegrationTesting project).
        .package(url: "https://github.com/huggingface/swift-transformers", from: "1.3.0"),
        .package(url: "https://github.com/apple/swift-argument-parser", from: "1.3.0"),
    ],
    targets: [
        .target(
            name: "OCRCore",
            dependencies: [
                .product(name: "MLXVLM", package: "mlx-swift-lm"),
                .product(name: "MLXLMCommon", package: "mlx-swift-lm"),
                .product(name: "Tokenizers", package: "swift-transformers"),
            ]
        ),
        .executableTarget(
            name: "ocrdemo",
            dependencies: [
                "OCRCore",
                .product(name: "ArgumentParser", package: "swift-argument-parser"),
            ]
        ),
        .executableTarget(
            name: "OCRDemoApp",
            dependencies: ["OCRCore"]
        ),
    ]
)
