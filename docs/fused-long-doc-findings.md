# Fused long-document findings — 2026-09-09/10, branch head 7ee04c6

Stress test of `transcribeFused` on Gutenberg Alice (92 pages, 13pt Georgia,
`Fixtures/alice.txt` + `make-book.swift`; base mode = 273 tokens/page). Temperature 0,
n-gram guard on. Two distinct failure modes were isolated.

## 1. Prefill-length band bug (branch bug, reproduced in BOTH models)

A fused prompt whose single prefill forward lands in a band of roughly
**8.2k–8.75k tokens (30–32 pages)** produces degenerate output from the very first
token (LaTeX-counting loop, e.g. `\beta_1 … \beta_3779`, straight to the token cap —
transcription never starts). Deterministic and reproducible: pages 1–32 fail
byte-identically across runs, while pages 1–29 and pages 1–33/34/36 are clean.

| Pages (prefill ≈ 273/page) | First tokens |
|---|---|
| 28, 29 | clean transcription |
| 30, 31, 32 | degenerate from token 1 |
| 33, 34, 36 | clean transcription |

**The ring cache is exonerated**: DeepSeek-OCR (plain `KVCacheSimple`, same MLA
language tower) run fused at 31 pages degenerates identically ("1,00000000…"). The
defect is in the shared path — MLA attention / mask / SDPA behavior for a single
forward at those sequence lengths. Band edges are known only to ±273 tokens (page
granularity); a prompt-padding probe was discarded as confounded (the prompt is a mode
selector). **Open: root-cause in mlx-swift-lm** — this is PR-473-relevant and was found
by this repo's canary role. Not yet checked against Python mlx-vlm (queued in STATE).

Repro (60-token probe is enough to classify):

```bash
swift Fixtures/make-book.swift Fixtures/alice.txt /tmp/alice-31.pdf 31
swift run -c release ocrdemo /tmp/alice-31.pdf --fused --chunk-pages 99 --max-tokens 60
```

## 2. Mid-decode degradation at large page counts (likely model-inherent)

Above the band, single fused generations start clean but drift and then loop late in
the decode: 48 pages derails ≈ page 39; 92 pages (25.2k prefill) derailed ≈ page 22 in
the unchunked run. 36 pages is clean end to end. Pattern is gradual and scales with
page count — consistent with the 6-bit decoder attending over an ever-larger retained
image prefix with a 128-token decode ring. Python parity unchecked.

## Mitigation shipped

`transcribeFused` chunks documents into ≤28-page fused generations (~7.7k prefill:
below the band, with decode margin) and synthesizes a `<PAGE>` marker between chunks.
The full 92-page book transcribes via 4 chunks — see `scripts/gate-book.sh` for the
verification. Known quirk: one hallucinated leading header line per chunk.

Earlier sweep data (24p 58.5s / 36p 115s / 48p 191s; peak footprint 21.4 GB unchunked,
14.5 GB chunked) retained for reference.
