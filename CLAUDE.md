# CLAUDE.md — deepseek-ocr-demo

## Hard invariant — the dependency IS the experiment
This app exists to run the PR #473 branch of mlx-swift-lm end to end. Package.swift pins
`file:///Users/johnauxillos/Developer/mlx-swift-lm` at branch `feature/deepseek-unlimited-ocr`.
Never repoint it at upstream or at `stable` while PR 473 is open — garbage output here is
SIGNAL (it caught a BOS regression once), not a demo bug to paper over. After the PR merges
upstream, switch to `https://github.com/ml-explore/mlx-swift-lm` and delete this section.
New commits on the branch are picked up by `swift package update` (SwiftPM reads committed
state, not the working tree).

## What this is
Two-pane macOS demo: drag a PDF into the left pane, watch VLM-OCR text stream into a
continuous document on the right. Models: DeepSeek-OCR and Unlimited-OCR, loaded from local
packs (see below). Also a CLI (`ocrdemo`) that proves the pipeline first — CLI-logic-first.

## Stack & rules
- Swift 6.3+ / SwiftUI, macOS-first. MLX via the pinned mlx-swift-lm branch (MLXVLM product
  only — do not depend on MLXFoundationModels; it does not compile on the Xcode 27 beta).
- `swift test` cannot evaluate MLX tensors (metallib — see ~/.claude/skills/swift-traps).
  Tensor-touching verification runs through the CLI (`swift run ocrdemo …`); unit tests cover
  non-tensor logic only.
- Model packs (local, HF-cache layout under `~/models/`):
  - `~/models/majentik/Unlimited-OCR-MLX-6bit` (known: stale safetensors index; loader falls
    back to `model.safetensors` — expected, not a bug)
  - `~/models/mlx-community/` cache holds `DeepSeek-OCR-4bit`
- Prompt is a mode selector for these models: default `document parsing.` (no trailing
  space). Crop modes: `gundam` (default) / `base` via `DeepseekOCRProcessor.modeContext(_:)`.
- Local-only repo. Never `git push` without asking. Publishing to github/jyauxi is a STATE
  decision after PR 473 lands.

## Verify
- CLI smoke: `swift run ocrdemo Fixtures/sample.pdf --check --model <deepseek|unlimited>`
  diffs against `Fixtures/expected/sample.<model>.txt` — exit 0 for both models is the
  gate. Run it after every `swift package update`; it is this repo's reason to exist.
- App: launch, drag `Fixtures/sample.pdf`, screenshot both panes mid-stream.
