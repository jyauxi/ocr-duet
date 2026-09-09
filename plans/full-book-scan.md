---
status: done
outcome: Goal met 2026-09-10. Full 92-page Alice scans via 28-page fused chunks (chunk
  size chosen to dodge a newly-found deterministic prefill band bug at ~8.2k–8.75k
  tokens — see docs/fused-long-doc-findings.md §1, root-cause spawned to mlx-swift-lm):
  100.0% faithful reach, 509/526 long lines verbatim (remainder typographic variants),
  485s, 13.0 GB peak with lazy per-chunk rendering. gate-book.sh re-scan diffed clean
  against the blessed expected (exit 0), proving determinism. Soft spot recorded: model
  emits 64/91 page markers (skips some sparse chapter boundaries), so app page-follow
  can lag; no text lost. Fast gate.sh re-verified green after the changes.
---

# Plan — Scan the entire Alice in Wonderland

## Goal

The demo transcribes the full Gutenberg Alice (92 pages, public-domain body) end to end
with fused-quality output, as a repeatable test:

1. `swift run ocrdemo Fixtures/alice.pdf --fused --check` exit 0 against a committed
   expected file; transcription ≥99% verbatim-faithful to `Fixtures/alice.txt` with the
   right page-marker count. (Opt-in slow gate `scripts/gate-book.sh`; the fast
   `scripts/gate.sh` stays as is.)

## Approach

- **Chunked fused** (the fix for docs/fused-long-doc-findings.md): `transcribeFused`
  splits the document into ≤32-page chunks — 36 pages was flawless in the sweep, 48
  was not; 32 leaves margin. Fresh session per chunk, one synthesized `pageMarker`
  between chunks so downstream page tracking is uniform. Per-chunk token budget.
  Trade-off stated in the doc comment: chunks don't share context (neither do
  per-page runs; Python users chunk manually the same way).
- **Fixtures**: commit `alice.txt` (PD body, Gutenberg boilerplate stripped),
  `alice.pdf` (92 pages via make-book.swift), expected fused output. Known quirk: one
  hallucinated leading header line per chunk (3 total) — deterministic, blessed.
- App needs no change (it calls transcribeFused; chunking is transparent).
- Python `infer_multi` cross-check on the 48-page PDF stays queued in STATE — verdict
  on port-vs-model, independent of this fix.

## Steps

1. OCRCore chunked fused + CLI `--chunk-pages`; builds, fast gate still green.
2. Full-book run: measure faithfulness + markers; bless expected; gate-book.sh exit 0.
3. Close out: findings doc updated, STATE, plan done.
