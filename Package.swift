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
            branch: "feature/deepseek-unlimited-ocr")
    ],
    targets: [
        .target(
            name: "OCRCore",
            dependencies: [
                .product(name: "MLXVLM", package: "mlx-swift-lm"),
                .product(name: "MLXLMCommon", package: "mlx-swift-lm"),
            ]
        ),
        .executableTarget(
            name: "ocrdemo",
            dependencies: ["OCRCore"]
        ),
        .executableTarget(
            name: "OCRDemoApp",
            dependencies: ["OCRCore"]
        ),
    ]
)
