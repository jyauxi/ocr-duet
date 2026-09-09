# Fused long-document findings — 2026-09-09, branch head 7ee04c6

Stress test of `transcribeFused` (Unlimited-OCR 6bit) on Alice's Adventures in
Wonderland (Project Gutenberg #11, boilerplate stripped, 144,599 chars), paginated to
US-letter at 13pt Georgia via `Fixtures/make-book.swift` → 92 pages. Runs at
temperature 0, `--max-tokens 131072`, n-gram guard on (`unlimitedOCRMultiPage`).

| Pages | Time | Output | `<PAGE>` markers | Faithful (verbatim vs source) |
|------:|-----:|-------:|-----------------:|------------------------------|
| 12 | 23.4s | 26,149 | 11/11 | 100% |
| 24 | 58.5s | 51,401 | 23/23 | 99% (all pages) |
| 36 | 115.2s | 75,644 | 35/35 | 99% (all pages) |
| 48 | 191.3s | 92,283 | 38/47 | 82% — derails ≈ page 39 |
| 92 | 202.3s | 76,426 | 23/91 | 25% — derails ≈ page 22 |

Failure mode past the limit: transcription drifts into hallucinated prose, then a
repetition loop the n-gram guard visibly fights (mutated punctuation/junk variants of
the looped line, frozen det box). Peak memory footprint 21.4 GB on the 92-page run
(weights + retained prefix KV; decode ring stays at 128 tokens by design — the prefix,
including every page's image tokens, is retained in full).

Reading: derail onset moves EARLIER as the page count grows (36 pages flawless; 48
derails near its end; 92 derails a quarter in). No hard cliff at a power-of-two token
boundary. That pattern fits attention dilution over an ever-larger retained image
prefix (6-bit decoder, 128-token decode window) rather than a ring-wraparound port bug —
wraparound is exercised identically (thousands of times) in the flawless 24/36-page
runs. **Not confirmed against Python**: mlx-vlm Unlimited `infer_multi` has not been
run on these PDFs; do that before treating this as model-inherent in any PR-473
discussion.

Practical demo bound: fused is flawless to ~36 pages at this density. For longer
documents, chunk fused runs (~32-page batches) — not wired up; per-page mode handles
any length today.

Reproduce:

```bash
swift Fixtures/make-book.swift <gutenberg-body.txt> /tmp/book.pdf [maxPages]
swift run -c release ocrdemo /tmp/book.pdf --fused --max-tokens 131072
```
