# Model notes — DeepSeek-OCR and Unlimited-OCR

What each model does, how to drive it, and what it does that will surprise you.
Written from measurements taken in this repo; every claim here should be checkable
against a fixture or a source line. Where something is believed but not verified,
it says so.

Companion docs: [fused-long-doc-findings.md](fused-long-doc-findings.md) for the
long-document failure band in detail.

## The two in one paragraph

They are the same model with one difference. Unlimited-OCR is DeepSeek-OCR plus a
different KV-cache policy: in the port it is a 60-line file of typealiases and a
single `newCache()` override returning a ring cache instead of an unbounded one.
Same vision stack (SAM + CLIP), same 16× convolutional compressor, same MoE
decoder, same processor. What changes is that Unlimited's cache stays a fixed size
during decode, so output length stops driving memory — which is what makes
whole-document runs practical.

## The prompt is a mode selector, not an instruction

This is the single most important thing to know. These packs do not take
instructions. The prompt string selects a mode, and each pack has its own
vocabulary of them. Passing one model's selector to the other does not error — it
silently picks whatever that string happens to mean there, which is how a wrong
prompt hides for weeks.

The registry in mlx-swift-lm records the intended default per pack:

| pack | `defaultPrompt` | what it selects |
|---|---|---|
| `mlx-community/DeepSeek-OCR-5bit` | `Free OCR.` | plain transcription |
| `majentik/Unlimited-OCR-MLX-6bit` | `document parsing.` | grounded layout |

`Multi page parsing.` is the fused whole-document selector (Python Unlimited's
`infer_multi`). Trailing whitespace matters: the packs' chat templates append their
own separator, so `document parsing. ` with a trailing space double-spaces the
tokenized prompt relative to Python callers.

**What this repo does:** each model gets its own registered selector. With no
`--prompt`, `OCRModelKind.registeredDefaultPrompt` reads
`VLMModelFactory.shared.configuration(id:).defaultPrompt` for the selected pack, so
DeepSeek-OCR runs `Free OCR.` and Unlimited-OCR runs `document parsing.`; a fused
run uses `Multi page parsing.` instead. `--prompt` overrides all of it. The CLI
prints the selector it used (`[ocrduet] prompt "Free OCR."`), so a gate log records
which mode produced which output.

Until 2026-09-10 the demo sent `document parsing.` to both models, which ran the
canary's DeepSeek leg outside the mode PR 473 registers for it.

### Measured: does `Free OCR.` change DeepSeek output here?

**No — not on this repo's fixtures.** Both prompts were run through DeepSeek-OCR at
temperature 0 on the pinned branch (`53b39ef`), gundam mode, and the full generations
compared byte for byte:

| page set | `document parsing.` | `Free OCR.` | result |
|---|---|---|---|
| `sample.pdf` (1 page) | 390 chars, 3.5 s | 390 chars, 2.8 s | **byte-identical**, sha256 `99787a05…` for both, and equal to `Fixtures/expected/sample.deepseek.txt` |
| `multipage.pdf` (3 pages) | 596 bytes | 596 bytes | **byte-identical** (`cmp` exit 0) |

So the fix is a correctness fix, not a quality fix: it puts each model in its
registered mode and removes a discrepancy a reviewer would otherwise have to ask
about, and it left every expected file unchanged — `./scripts/gate.sh` stayed at
exit 0, 3/3 PASS, with no fixture regenerated.

Read the null result narrowly. It is four pages of clean synthetic text laid out by
this repo's own generator scripts, where DeepSeek has little to disagree with itself
about. It is **not** evidence that the two selectors are interchangeable on scans,
photographs, dense tables, or non-Latin pages, and the registry value stays the
default regardless of what a wider sample would show.

## DeepSeek-OCR

**Use it for:** a page at a time, when you want the text and nothing else.

**Output:** plain text. No markup, no coordinates.

**Crop modes** (`DeepseekOCRProcessor.Mode`, selected via `modeContext(_:)`):

- `gundam` (default) — a 1024² global view plus 640² local tiles when the page is
  larger than 640×640. Tile cap 9 for DeepSeek (`deepseekMaxNumTiles`).
- `base` — global view only, no tiling.

**Quirks**

- It answers to Unlimited's `document parsing.` selector with plain text rather
  than erroring, so a mis-set prompt looks like success — on this repo's fixtures it
  answers with byte-identical plain text (measured above), which is exactly why the
  wrong selector survived here for weeks.
- Grounding markup exists in the vocabulary (`<|ref|>`, `<|det|>`) but the plain
  transcription mode does not emit it.

## Unlimited-OCR

**Use it for:** whole documents in one pass, and for anything where you want to
know *where* the text was.

**Output: grounded, not plain.** Every span is preceded by a region type and a box:

```
<|det|>title [113, 65, 533, 98]<|/det|>Streaming OCR Demo
<|det|>text [112, 130, 816, 182]<|/det|>This page exists to exercise …
```

Coordinates are `[x1, y1, x2, y2]`, normalized 0–1000. Across this repo's committed
fixtures there are 689 detections carrying four region labels: `text` (674),
`title` (13), `header` (1), `footer` (1). Treat the output as a rough layout tree,
not a transcript — anything that displays it as text must strip or parse the markup
first.

**Fused multipage.** With `Multi page parsing.`, every page is prepared at 1024²
base (no gundam tiles) and the whole document is prefilled in one generation,
roughly 273 tokens per page. Pages are separated in the output by `<PAGE>`, which
can straddle streaming chunk boundaries — scan accumulated text for it, not each
chunk. Tile cap rises to 32 (`unlimitedMaxNumTiles`) for extreme aspect ratios.

**The ring cache.** `sliding_window_size` defaults to 128 when the config omits it.
Prefill retains the whole prompt and image KV; decode then overwrites a ring of
that size, so the cache is constant-size regardless of output length. A consequence
worth knowing: a caller-requested `maxKVSize` cannot be honored on this path,
because the reference prefix must be retained. The port accepts the request and
reports it as ignored rather than throwing.

**Quirks**

- **Long fused prefills derail in a band.** 30–32 pages (~8.2k–8.75k tokens)
  degenerate into counting loops; 28–29 and 33–36 are clean. This is
  model-inherent, not a port defect — Python mlx-vlm on the same MLX core derails
  identically on identical input, and port parity was verified to ~0.2% layer
  deltas. Mitigation in this repo: chunk fused runs at `fusedChunkPages = 28`.
  Full elimination table in [fused-long-doc-findings.md](fused-long-doc-findings.md).
- **Single fused generations of ~48+ pages drift mid-decode**, separately from the
  band above. Same mitigation.
- **Every run so far opens with a line that is not on the page** — `2014年1月1日`
  on the sample fixture, `2013-10-20 10:00 AM` on the multipage one, `2.2.2` on the
  book. DeepSeek runs show nothing equivalent. Not investigated; cause unknown.
  These lines are checked in as the first line of each `Fixtures/expected/*.unlimited*.txt`
  golden, because `--check` is a byte-exact diff of the whole generation. Each of those
  files carries a `#|` header pointing back here, so nobody meets the fabricated date
  believing it is ground truth.
- **The published pack ships a stale `model.safetensors.index.json`** naming a shard
  that is not in the repo. The loader falls back to `model.safetensors`, so it works,
  but a strict loader would fail.

## Shared quirks

- **The BOS token is not in the chat template.** Python prepends it by hand inside
  the processor. Any pipeline that renders the template and tokenizes without
  special tokens must prepend it too, or both packs produce degenerate,
  image-independent output — text that ignores the image entirely. This is not
  subtle when it happens, but it is invisible in unit tests whose tokenizer stub
  supplies the token itself.
- **Detections do not survive the port's own parser.**
  `DeepseekOCRSpecialTokens.parseDetections(from:)` matches double brackets
  (`[[x1, y1, x2, y2]]`); the layout mode emits single. On this repo's fixtures the
  parser returns nothing. **Unverified:** the double-bracket form may be what the
  `<|ref|>` locate mode emits, in which case the parser covers one of two real
  formats. Confirm against Python mlx-vlm before changing anything.
- **`Detection` keeps only coordinates.** The region label — the part that makes the
  output a layout — is discarded.

## Open questions

- Which bracket form does locate mode actually emit? Needs Python mlx-vlm installed.
- What produces the spurious first line on Unlimited runs?
- Does DeepSeek-OCR have its own grounded mode, and what selects it?
