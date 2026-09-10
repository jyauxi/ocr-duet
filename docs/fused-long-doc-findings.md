# Fused long-document findings — 2026-09-09/10, branch head 53b39ef

Stress test of `transcribeFused` on Gutenberg Alice (92 pages, 13pt Georgia,
`Fixtures/alice.txt` + `make-book.swift`; base mode = 273 tokens/page). Temperature 0,
n-gram guard on. Two failure modes were isolated; §1 was root-caused on 2026-09-10.

## 1. Fragile band at 30–32-page fused prefills — model-inherent, NOT a port bug

A fused prompt of 30–32 pages (prefill ≈ 8.2k–8.75k tokens) deterministically
degenerates from the first decoded token into a counting loop (LaTeX `\beta_{1}…`,
years `2015-2016-2017-…`); 28–29 and 33–36 pages are clean. Verified NOT to be a
PR-473 port defect — the full elimination run, all on identical inputs (token count
8,469, bit-identical embeddings both sides):

| Stack (mlx core) | Prefill | 31-page result |
|---|---|---|
| Swift 0.31.1 (pinned) | single or 2048-chunked | degenerate |
| Python mlx-vlm 0.6.6 on core 0.31.1 | single or chunked | degenerate — same year-loop |
| Python on core 0.32.2 | single or chunked | clean transcription |
| Swift on core 0.32.2 (mlx-swift main ab924c8) | single | degenerate |

Also individually exonerated by experiment: vision features (per-page fingerprints
identical across page counts), embedding merge, mask mode (.causal vs array), fused
SDPA (manual unfused attention reproduces), ring-cache allocation (step override) and
storage (pure-tensor round-trip), generate-loop machinery (hand-rolled greedy loop
reproduces), decode attention, ropeOffset. Prefill last-position logits stay
plausible; forcing the "correct" first token still derails — the whole decode basin
is degenerate.

Reading: at these lengths the model's state sits near a basin boundary and is
hypersensitive to sub-percent numeric differences; three numerically-valid stacks
fall in, one (Python/0.32.2) happens to escape. Swift↔Python layer-state parity is
~0.2% (framework kernel-order noise), embeddings exact — the port computes what
Python computes. No mlx-swift-lm change fixes this; a core bump does not either.

**Mitigation (shipped): keep fused chunks ≤28 pages** (`OCRPipeline.fusedChunkPages`),
comfortably inside the robust regime. Full-book gate (`scripts/gate-book.sh`) passes
deterministically.

Repro probes (60-token cap classifies in ~60s):

```bash
swift Fixtures/make-book.swift Fixtures/alice.txt /tmp/alice-31.pdf 31
swift run -c release ocrduet /tmp/alice-31.pdf --fused --chunk-pages 99 --max-tokens 60
```

## 2. Mid-decode degradation at large page counts (likely model-inherent)

Above the band, single fused generations start clean but drift and loop late in the
decode: 48 pages derails ≈ page 39; 92 pages (25.2k prefill) ≈ page 22. 36 pages is
clean end to end. Consistent with the 6-bit decoder attending over an ever-larger
retained image prefix with a 128-token decode ring. The ≤28-page chunking mitigates
this too.

Reference numbers: 24p 58.5s / 36p 115s / 48p 191s unchunked; full book chunked 485s,
13.0 GB peak (lazy per-chunk rendering).
