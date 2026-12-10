# CLAUDE.md — ocr-duet

## Hard invariant — the dependency IS the experiment
This app exists to run the PR #473 branch of mlx-swift-lm end to end. Package.swift pins
`https://github.com/jyauxi/mlx-swift-lm` at `revision:` — the exact fork commit PR 473 is
opened from (`a07b5fe`), so a reviewer's clone runs what the PR proposes and no
`swift package update` can move it. Never repoint it at upstream or at `stable` while
PR 473 is open — garbage output here is SIGNAL (it caught a BOS regression once), not a
demo bug to paper over. After the PR merges upstream, switch to
`https://github.com/ml-explore/mlx-swift-lm` and delete this section.
To pick up new commits on the branch, push to the fork first, then bump `PR_REVISION` in
`scripts/use-dependency.sh`, re-run `scripts/use-dependency.sh fork`, and gate.
`scripts/use-dependency.sh <fork|local|upstream>` does the switching; `swift package edit
mlx-swift-lm --path ../mlx-swift-lm` is the working-tree option for iterating on a fix.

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
- `swift test` cannot evaluate MLX tensors: SwiftPM's test bundle does not carry MLX's
  default metallib, so any tensor evaluation traps at runtime.
  Tensor-touching verification runs through the CLI (`swift run ocrduet …`); unit tests cover
  non-tensor logic only.
- Model resolution: `--model-path` / `$OCRDUET_*_PATH` override → plain `<org>/<name>`
  pack under `$OCRDUET_MODELS_DIR` (default `~/models` — one maintainer's filing habit, not
  a convention; do not present it as the normal path) → Hub download by id, which serves an
  already-cached snapshot without network. Keep the local branch: it is the gates' fast
  path. Unlimited's stale safetensors index is expected; the loader falls back to
  `model.safetensors`.
- Prompt is a mode selector, not an instruction, and it comes from the pack: with no
  `--prompt` each model uses `ModelConfiguration.defaultPrompt` from the branch registry
  via `OCRModelKind.registeredDefaultPrompt` (DeepSeek `Free OCR.`, Unlimited `document
  parsing.`, fused `Multi page parsing.`) — never hard-code one selector for both. The
  lookup keys on `registryID` (the one quantization the branch registers per family), not
  on the downloaded pack: DeepSeek runs the 4-bit pack, the registry knows the 5-bit id. No
  trailing space. Crop modes: `gundam` (default) / `base` via
  `DeepseekOCRProcessor.modeContext(_:)`. The one exception: `--authors-eval` (the
  OmniDocBench benchmark only) applies each model's published evaluation settings,
  `OCRModelKind.authorsEvalSettings`, which set DeepSeek's prompt to its grounding selector
  when `--prompt` is not given.

## Published — write for the stranger who cloned it
This repo is public at https://github.com/jyauxi/ocr-duet (default branch `main`), and
PR 473's reviewer is invited to clone and run it. Every tracked file has to work on a
machine that is not this one: no `$HOME` paths, no scripts that live only in `~/.claude`,
no personal names, no citation of a commit the fork cannot serve — check with
`git fetch https://github.com/jyauxi/mlx-swift-lm <sha>` before citing one, and sweep with
`/usr/bin/grep`, since the inline shims skip gitignored paths. Commit freely; the
maintainer pushes.

## Verify
- CLI smoke: `./scripts/gate.sh` is the gate — every row of `Fixtures/MANIFEST.json`
  (both packs, every registered prompt mode, DeepSeek grounding with the port's own
  detection parser asserted, fused multipage), each diffed byte-for-byte against
  `Fixtures/expected/`, with the line distance to the mlx-vlm reference printed and never
  gated; exit 0, with SKIP rows allowed. Run it after every dependency change; it is this repo's reason to exist.
  Re-bless with `scripts/bless.sh <name>` only for a cause you name in the commit. The
  commit records each row's parity before and after. The port runs mlx-vlm 0.8.0's own
  prefill (2048-token chunks, then the last prompt token alone) and its bf16 MoE gate, so a
  row whose parity grows is compared with its `Fixtures/python/` file: its words must be the
  same, apart from leading markdown markers (`#`, `**`), and its `<|det|>` boxes within 10
  units (1% of the grid). Anything else is a regression: find it, and re-bless only if it
  is traced to a bf16 tie (the invoice grounding row's last region is one: a single step at
  the page end). The book scan is judged against its source text: no differing run of 40
  words or more, and a difflib word-sequence match no more than 0.03 below the last blessed
  book's (0.943 at the current one).
- Unit: `swift test` runs `Tests/OCRCoreTests`, the non-tensor rules in OCRCore; a rule
  that needs no model is tested there, not through the gate. `python3 -m unittest discover
  scripts/tests` covers the gate's helpers.
- Benchmarks (`bench/`, docs/benchmarks.md) are run by hand, never a gate: hours of
  generation. `python3 -m unittest discover -s bench/tests -t .` tests their rules on
  made-up samples (the `scripts` lane). `bench/score.py` owns every scoring rule,
  `bench/fetch.py` every fetch and checksum. Commit no dataset content: no Fox pages, ground
  truth or output on them (CC BY-NC-SA), no Alice scan pages, texts or outputs, no
  OmniDocBench pages, ground truth, page names or outputs (its data is "for research
  purposes only and not for commercial use"; its toolkit is Apache-2.0, downloaded, not
  vendored, and run by `score.py` in its own pinned Python 3.10 environment); only
  scripts, pins and the scores in `bench/results/`. Data and runs live under
  `$OCRDUET_BENCH_DIR`. Python never runs a model.
- A manifest row whose output cannot be blessed at the current pin carries a `skip` reason;
  the gate prints it as SKIP. Remove the skip when the pin moves and the row passes.
- App: launch, drag `Fixtures/sample.pdf`, screenshot both panes mid-stream.

## Merge
`scripts/merge.sh <branch>` is the only way `main` moves; its rules are `merge-gate.toml`,
run by the maintainer's shared merge engine `merge-gate` (not needed to build, run or gate
the app). A docs or comments change runs no build; code runs the lanes its paths map to
(`unit`, `duet-gate`); `scripts/merge.sh --release-lanes` adds the book scan.
