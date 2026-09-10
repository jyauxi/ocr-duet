# STATE — ocr-duet

<!-- Single source of truth for this project. No line cap: never cut an item to save space.
     Agents: read this file before proposing or implementing ANYTHING.
     Update in the same commit as the work it describes. -->

## Now

- Demo built and Verified; plans [two-pane-demo](plans/two-pane-demo.md) and
  [fused-unlimited](plans/fused-unlimited.md) closed (`done`). Canary status: green at
  branch head `7ee04c6` on all three paths (per-page ×2 models, fused). Gate:
  `./scripts/gate.sh`.

- **Publication prep 2026-09-10 — 3 of 4 blockers cleared, 1 open by design.**
  Done: model resolution works for someone who is not John (override → local pack → Hub
  download); README.md; MIT LICENSE. NOT done, deliberately: Package.swift still pins
  `file:///Users/johnauxillos/Developer/mlx-swift-lm`, because the fork branch on GitHub
  does not yet carry the PR-473 fix commits — swapping the URL now would pin broken code.
  The exact replacement line and the required order are recorded in CLAUDE.md's hard-
  invariant section. Nothing here was pushed and no GitHub repo was created.

## Next

- (none — band bug root-caused 2026-09-10, no code change needed beyond the shipped
  chunking mitigation; see Done and docs/fused-long-doc-findings.md §1)
- After PR 473 merges upstream: repoint Package.swift at ml-explore/mlx-swift-lm main,
  delete the hard-invariant section in CLAUDE.md.
- Publish to github.com/jyauxi/ocr-duet. Remaining, in order: (1) push the PR-473 fix
  commits to `jyauxi/mlx-swift-lm feature/deepseek-unlimited-ocr`; (2) swap the
  Package.swift pin to that URL (line in CLAUDE.md); (3) `swift package update` +
  `./scripts/gate.sh` green against the pushed branch; (4) create the repo and push.
  Fixture licensing checked 2026-09-10 and clear — see Done.
  Two smaller publication items, both John's call: the trunk branch is still `master`
  (GitHub's default for a new public repo is `main`), and the app's new download-status
  line has no screenshot in design/two-pane/ because it only appears during a real Hub
  download — capture one on the first clean-machine run if it is worth having.

## Done

<!-- One line each, newest first. Entries are kept, not deleted for space. -->

- 2026-09-10 — Publication prep: **model resolution no longer assumes John's disk.**
  `OCRModelKind.resolveSource` orders explicit override (`--model-path`, or
  `$OCRDUET_DEEPSEEK_PATH` / `$OCRDUET_UNLIMITED_PATH` — a missing override directory is an
  error, not a silent fallback) → local pack under `~/models` → Hub download by model id
  through `VLMModelFactory.loadContainer(from:using:configuration:)`. `HubDownloader` is
  the hand-expansion of the branch's `#hubDownloader()` macro, for the same reason as
  TransformersTokenizerLoader (the MLXHuggingFace product drags MLXFoundationModels via
  its default trait). New CLI `--from-hub` ignores local packs so the first-time-user path
  is reachable on a machine that has them. Verified: `./scripts/gate.sh` exit 0 captured
  directly (local packs still take the fast path, `[ocrduet] using local pack …`);
  Package.resolved byte-identical, so the branch pin still resolves `7ee04c6`; both
  override-missing errors exercised; `--from-hub` with `HF_HUB_CACHE` at a temp dir really
  fetched from the Hub (HF cache layout created, "≈2.8 GB" announcement, live 0%/2%
  progress) — cut off before the full 2.8 GB, so the download-to-completion-and-load leg is
  Executed-partial, not Verified.

- 2026-09-10 — README.md written for the public purpose (verify PR 473): the two flows and
  how they differ, clean-clone quickstart for CLI and app, model resolution table with
  download sizes and the HF cache location, both gate scripts, the ≤28-page fused chunk
  limit pointing at docs/fused-long-doc-findings.md, the design/two-pane screenshots, and
  a plain statement of why the PR-473 branch pin exists. MIT LICENSE added, copyright John
  Auxillos, body byte-identical to mlx-swift-lm's (diff-verified).

- 2026-09-10 — Fixture provenance verified by inspection, not by handover note:
  `sample.pdf` / `multipage.pdf` are text written for this repo and drawn by the committed
  `make-sample.swift` / `make-multipage.swift`; `alice.txt` is the body of Alice's
  Adventures in Wonderland (Carroll, 1865, public domain) from the Project Gutenberg
  edition with all PG boilerplate/trademark stripped (grep for "gutenberg"/"license"
  returns nothing); `alice.pdf` is paginated from it by `make-book.swift`. Recorded in
  README.md.

- 2026-09-10 — Targets renamed to match: CLI `ocrdemo` → `ocrduet` (command + binary +
  stderr prefix), app `OCRDemoApp` → `OCRDuetApp`. Scripts and live docs updated; closed
  plans and this ledger keep the old names as history. Rebuild + gate.sh PASS exit 0.

- 2026-09-10 — Renamed to **ocr-duet** (repo dir, package, docs, file headers): the demo
  represents TWO models, and the app now says so explicitly — window title
  "OCR Duet — DeepSeek-OCR & Unlimited-OCR", empty-state copy naming both flows.
  Screenshots re-captured (incl. new duet-empty-state.png); gate.sh re-run PASS exit 0.

- 2026-09-10 — Band bug root-caused (supersedes the 09-10 CANARY entry's suspicion):
  NOT a PR-473 port defect. Python mlx-vlm on the same mlx core (0.31.1) derails
  identically on identical input; Python on core 0.32.2 recovers, but Swift on core
  0.32.2 (mlx-swift main) still derails — the model is numerically fragile at
  30–32-page fused prefills and basin choice is stack-dependent. Port parity verified
  (bit-identical embeddings, ~0.2% layer deltas). Every port component exonerated by
  experiment. Fix = stay out of the regime: the ≤28-page chunking already shipped.
  Full elimination table: docs/fused-long-doc-findings.md §1. Spawn-task chip dismissed.
- 2026-09-10 — Full-book goal met: entire Alice (92p) scans via 28-page fused chunks —
  100.0% faithful reach, 509/526 long lines verbatim (rest typographic variants), 485s,
  13.0 GB peak (lazy per-chunk rendering). Known soft spot: model skips some <PAGE>
  markers at sparse chapter transitions (64/91), so app page-follow can lag; no text
  lost. Gate: scripts/gate-book.sh.
- 2026-09-10 — CANARY FINDING (supersedes 09-09 diagnosis): deterministic prefill-length
  band ~8.2k–8.75k tokens (30–32 pages) degenerates from token 1 in BOTH models (plain
  cache too — ring cache exonerated); shared MLA/SDPA path suspected. Separate gradual
  mid-decode degradation ≥48p stands. docs/fused-long-doc-findings.md; spawn-task filed
  for the mlx-swift-lm root-cause.
- 2026-09-09 — Long-document fused stress test (Gutenberg Alice, 92 pages): flawless to
  36 pages; derails at 48p (~page 39) and 92p (~page 22). Initial diagnosis (attention
  dilution only) superseded by the 09-10 band finding above.
- 2026-09-09 — Fused-unlimited plan done: app reworked to the two contrasting flows —
  DeepSeek user-paced per-page (page stepper + Run → chat block per page) vs Unlimited
  fused (one Start → single generation, left pane auto-advances on stream `<PAGE>`
  markers). Screenshots replaced in design/two-pane/; gate.sh (per-page + fused) exit 0.
- 2026-09-08 — Gate consolidated to one command: `ocrdemo <pdf> --check` with no --model
  runs BOTH packs, exit 0 only if both match. Verified: single invocation, both PASS.
- 2026-09-08 — Plan step 5 Verified + plan closed: app launched with sample PDF;
  screenshots (design/two-pane/) show DeepSeek mid-stream + complete and Unlimited
  complete in the right pane. Drop gesture itself not machine-driven (launch-arg seam
  reuses the drop handler's `open(_:)`).
- 2026-09-08 — Plan step 4: two-pane SwiftUI app over OCRCore (drop target + PDFKit
  preview left, monospaced auto-scrolling stream right; model/mode pickers, Run, Cancel;
  per-kind pipeline cache). Launch-arg seam (`OCRDemoApp <pdf> [--model …]`) reuses the
  drop handler's `open(_:)` for screenshot verification. Builds exit 0; live evidence in
  step 5.
- 2026-09-08 — Plan step 3 Verified: `ocrdemo` CLI + self-made `Fixtures/sample.pdf`
  (committed generator script); `--check` exit 0 captured for BOTH models. DeepSeek: clean
  plain-text transcription (390 chars, 3.3s). Unlimited: correct `<|det|>`-structured
  transcription; deterministically hallucinates one untagged leading "header" line on a
  headerless page (same shape as the PR-473 invoice golden) — model quirk, not regression.
- 2026-09-08 — Plan step 2: OCRCore pipeline (pack load via directory URL +
  swift-transformers tokenizer bridge, PDFKit page render, per-page ChatSession streaming
  as `AsyncThrowingStream<String>`); compiles exit 0. Tensor path verified in step 3.
- 2026-09-08 — Plan step 1 verified: `swift build` exit 0 on the scaffold; dependency
  resolves branch head `7ee04c6`, MLXVLM builds, MLXFoundationModels not in the graph.
- 2026-09-08 — Repo scaffolded: conventions files, plan, Package.swift pinned to the local
  PR-473 branch (12-commit fixed head `7ee04c6`).

## Dropped

<!-- Abandoned directions: one line + why. THE ZOMBIE-KILLER. -->

- Reusing mullev as the PR-branch canary — mullev pins an older fork revision by design
  (its STATE: "rebase the fork when newer VLMs matter — not in v1").
