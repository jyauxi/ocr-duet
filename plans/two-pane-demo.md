---
status: done
outcome: Both Goal gates Verified 2026-09-08 at branch head 53b39ef. CLI — `swift run
  ocrdemo Fixtures/sample.pdf --check` exit 0 for both models (expected outputs committed;
  DeepSeek plain-text transcription is character-perfect, Unlimited emits correct
  det-box-structured text plus one deterministic untagged header line). App — launched with
  the sample PDF, screenshots in design/two-pane/ show mid-stream and complete states for
  DeepSeek and complete for Unlimited. Caveat: the drop gesture itself was not
  machine-driven; the launch-arg seam calls the same open(_:) as the drop handler, so
  everything downstream of the gesture is verified.
---

# Plan — Two-pane streaming OCR demo

## Goal

A macOS app: drag a PDF into the left pane, the right pane fills with VLM-OCR text as it
streams — a continuous document across pages. Proven in this order:

1. CLI Verified: `swift run ocrdemo Fixtures/sample.pdf` streams plausible OCR text to
   stdout for both models; `--check` diffs full output against a committed expected file,
   exit 0 captured.
2. App Verified: launch, drag the sample PDF, screenshot showing text mid-stream in the
   right pane; a second screenshot at completion. Both models selectable.

## Approach

- **Dependency**: `Package.swift` pins the local repo by git-file URL at branch
  `feature/deepseek-unlimited-ocr` (committed state, currently `53b39ef`). Product: `MLXVLM`
  only. This makes the demo a live consumer test of the unpushed PR-473 fix commits.
- **Targets**: `ocrdemo` (executable, CLI) and `OCRDemoApp` (executable, SwiftUI app);
  shared `OCRCore` library target holding the pipeline so both stay thin.
- **Pipeline** (`OCRCore`):
  - PDF → pages: PDFKit (`PDFDocument`/`PDFPage`), render each page to a CGImage at a
    working resolution (target the model's useful input scale; gundam mode handles large
    pages via tiling — do not pre-shrink below legibility).
  - Page → tokens: `VLMModelFactory` load from the local pack directory; build `UserInput`
    with the page image, prompt `document parsing.`, mode context
    `DeepseekOCRProcessor.modeContext(.gundam)`; stream generation via the MLXLMCommon
    generate API's token stream. Consult the mlx-swift-lm-contrib skill's code-conventions
    reference and the branch's `Libraries/MLXVLM/README.md` OCR section for the exact API —
    do not guess signatures.
  - Multi-page: sequential, one page per generation, page-break marker between pages.
    (Unlimited multipage fused prepare is out of scope for v1 — per-page keeps both models
    on the same path.)
- **App**: `HSplitView`. Left: drop target + PDFKit preview of the loaded document. Right:
  monospaced `Text` in a `ScrollView` fed by an `@Observable` model appending streamed
  tokens on the MainActor; auto-scroll to the tail while streaming. Toolbar: model picker
  (DeepSeek-OCR 4bit / Unlimited-OCR 6bit), mode picker (gundam/base), Cancel.
- **Fixtures**: one small self-made PDF (`Fixtures/sample.pdf` — generated text page, no
  licensing question) + `Fixtures/expected/sample.txt` per model for `--check`.
- **Non-goals v1**: grounding/detection overlay boxes, Unlimited fused multipage, export,
  scanned-image import (PDF only), iOS.

## Steps

1. `Package.swift` + empty targets compile; dependency resolves the branch and builds
   MLXVLM without touching MLXFoundationModels (verify: `swift build` exit 0).
2. `OCRCore`: pack loading + single-image OCR returning an `AsyncThrowingStream<String>`.
3. `ocrdemo` CLI: args (path, `--model`, `--mode`, `--check`), PDF page iteration,
   streaming print; generate `Fixtures/sample.pdf` + expected outputs; capture exit-0
   evidence for both models.
4. `OCRDemoApp`: two-pane UI over `OCRCore`; drag-drop; streaming append; cancel.
5. Screenshots into `design/` (mid-stream + complete); wrap up STATE, close plan.

## Resolved questions

- Local loading: the demo passes a directory URL —
  `VLMModelFactory.shared.loadContainer(from: directory, using: tokenizerLoader)`; the
  `~/models` packs are plain `<org>/<name>` directories, not an HF snapshot cache, and
  `ModelConfiguration(id:)` would route through a `Downloader`. mlx-swift-lm 3.x ships no
  concrete tokenizer, so `OCRCore` bridges swift-transformers (`Tokenizers` product,
  ≥1.3.0) behind `MLXLMCommon.TokenizerLoader` — the branch's own macro expansion, written
  out by hand to avoid the `MLXHuggingFace` product (its default trait drags in
  `MLXFoundationModels`, which breaks on the Xcode 27 beta).
- The DeepSeek pack on disk is `mlx-community/DeepSeek-OCR-5bit` (matches
  `VLMRegistry.deepseekOCR5bit`), not the 4bit named in early notes.
