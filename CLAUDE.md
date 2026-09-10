# CLAUDE.md — ocr-duet

## Hard invariant — the dependency IS the experiment
This app exists to run the PR #473 branch of mlx-swift-lm end to end. Package.swift pins
`file:///Users/johnauxillos/Developer/mlx-swift-lm` at branch `feature/deepseek-unlimited-ocr`.
Never repoint it at upstream or at `stable` while PR 473 is open — garbage output here is
SIGNAL (it caught a BOS regression once), not a demo bug to paper over. After the PR merges
upstream, switch to `https://github.com/ml-explore/mlx-swift-lm` and delete this section.
New commits on the branch are picked up by `swift package update` (SwiftPM reads committed
state, not the working tree).

**TODO — publication blocker, do this and nothing else about the pin.** A public clone
cannot resolve a `file:///Users/johnauxillos/...` URL. The pin becomes, verbatim:

```swift
        .package(
            url: "https://github.com/jyauxi/mlx-swift-lm",
            branch: "feature/deepseek-unlimited-ocr"),
```

Order matters: the fork branch on GitHub does not yet carry the PR-473 fix commits, so
swapping the line before those commits are pushed pins broken code. Push the fix commits
to `jyauxi/mlx-swift-lm feature/deepseek-unlimited-ocr` FIRST, then swap the line, then
`swift package update` and re-run `./scripts/gate.sh` — a green gate against the pushed
branch is what makes the repo publishable. README.md already documents this line.

## What this is
A TWO-model demo — the name says so: OCR Duet puts DeepSeek-OCR and Unlimited-OCR side by
side in one two-pane macOS app. Drag a PDF into the left pane; the right pane streams OCR
text. Each model keeps its native flow: DeepSeek-OCR is user-paced page by page (one
session per page), Unlimited-OCR runs the whole document as fused generations. Models
resolve to a local pack or a Hub download (see below). Also a CLI (`ocrduet`) that proves
the pipeline first — CLI-logic-first.

## Stack & rules
- Swift 6.3+ / SwiftUI, macOS-first. MLX via the pinned mlx-swift-lm branch (MLXVLM product
  only — do not depend on MLXFoundationModels; it does not compile on the Xcode 27 beta).
- `swift test` cannot evaluate MLX tensors (metallib — see ~/.claude/skills/swift-traps).
  Tensor-touching verification runs through the CLI (`swift run ocrduet …`); unit tests cover
  non-tensor logic only.
- Model resolution: `--model-path` / `$OCRDUET_*_PATH` override → local pack under
  `~/models` (`mlx-community/DeepSeek-OCR-5bit`, `majentik/Unlimited-OCR-MLX-6bit`) → Hub
  download by id. Keep the local branch first — it is the gates' fast path. Unlimited's
  stale safetensors index is expected; the loader falls back to `model.safetensors`.
- Prompt is a mode selector for these models: default `document parsing.` (no trailing
  space). Crop modes: `gundam` (default) / `base` via `DeepseekOCRProcessor.modeContext(_:)`.
- Local-only repo. Never `git push`, and never create the GitHub remote — publishing to
  github.com/jyauxi/ocr-duet is John's call, made separately.

## Verify
- CLI smoke: `./scripts/gate.sh` is the gate — per-page check on sample.pdf (BOTH
  models) + fused check on multipage.pdf, each diffed against `Fixtures/expected/`;
  exit 0. Run it after every `swift package update`; it is this repo's reason to exist.
- App: launch, drag `Fixtures/sample.pdf`, screenshot both panes mid-stream.
