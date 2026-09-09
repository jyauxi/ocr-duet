---
status: done
outcome: Both flows Verified 2026-09-09 at branch head 7ee04c6. CLI — scripts/gate.sh
  exit 0 (per-page sample.pdf both models + fused multipage.pdf); fused output
  transcribes all 3 pages correctly in one generation with <PAGE> markers. App —
  screenshots in design/two-pane/ show the DeepSeek two-block per-page flow (page bar
  on 2 of 3) and the fused run mid-stream with the left pane auto-advanced to page 2
  while page 2's block streams, plus completion on page 3 of 3. Same caveat as the
  first plan — gestures (drop, button clicks) reach the code via the launch-arg seam
  calling the same open(_:)/start() the UI calls.
---

# Plan — Per-page DeepSeek UX + fused Unlimited multipage

## Goal

The demo shows each model's true shape, per the design agreed 2026-09-09:

1. **DeepSeek (per-page, user-paced)**: drag a PDF, left pane shows one page with page
   navigation; a Run press OCRs the displayed page into a chat-like block on the right
   (one session per page — the model's actual contract). Verified: CLI per-page check
   still green; app screenshots showing two sequential page blocks.
2. **Unlimited (fused, one job)**: Start runs ONE generation over all pages
   (`Multi page parsing.`, base mode @1024²/page, `unlimitedOCRMultiPage` n-gram guard —
   the Python `infer_multi` port). Text streams continuously; the left pane auto-advances
   on each `<PAGE>` marker in the stream. Verified: CLI `--fused --check` exit 0 against a
   committed expected file; app screenshot mid-stream with left pane past page 1.

## Approach

- **OCRCore**: `transcribeFused(pdfAt:prompt:maxTokens:)` — all pages in one
  `ChatSession` per the branch README's fused example (`modeContext(.base)`,
  `GenerationComponents(logitProcessorFactory:)`). Expose `fusedPrompt`
  (`Multi page parsing.`) and `pageMarker` (`<PAGE>`, observed in the PR-473 multipage
  golden). Per-page path gains a `pageIndex` variant; page rendering refactors to
  single-page.
- **App**: right pane becomes a list of chat-like blocks (header: page + model). DeepSeek:
  page stepper + Run-per-page. Unlimited: Start → fused; split blocks and advance the
  left-pane page at each `<PAGE>`; marker may straddle chunk boundaries, so scan the
  accumulated block text, not chunks. Mode picker disabled for Unlimited (fused = base by
  definition). No auto-start on drop; the launch-arg seam still auto-starts for
  screenshot verification.
- **Fixtures**: `Fixtures/make-multipage.swift` → `Fixtures/multipage.pdf` (3 distinct
  self-made pages); expected `Fixtures/expected/multipage.unlimited-fused.txt`.
- **Gate**: `scripts/gate.sh` = the one canary command: per-page check on sample.pdf
  (both models) + fused check on multipage.pdf. CLAUDE.md Verify points at it.

## Steps

1. OCRCore: fused + per-page-index APIs; builds.
2. CLI `--fused`; generate multipage fixture + expected; gate.sh; all checks exit 0.
3. App: chat blocks, page stepper, fused auto-advance; builds.
4. Screenshots (same commit as UI change): DeepSeek two-block flow, Unlimited fused
   mid-stream with advanced left pane. Close plan.
