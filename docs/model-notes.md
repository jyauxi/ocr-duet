# Model notes — DeepSeek-OCR and Unlimited-OCR

What each model does, how to drive it, and what it does that will surprise you.
Written from measurements taken in this repo; every claim here should be checkable
against a fixture or a source line. Where something is believed but not verified,
it says so.

Companion docs: [fused-long-doc-findings.md](fused-long-doc-findings.md) for the
long-document failure band in detail.

## The two in one paragraph

They are the same model with one difference. Unlimited-OCR is DeepSeek-OCR plus a
different KV-cache policy: in the port a `newCache()` override returns a ring cache
instead of an unbounded one, and three processor rules differ (one bare `<image>`, no
template-separator trim, a 32-tile cap), set by `DeepseekOCRProcessor.unlimited`.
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
| `mlx-community/DeepSeek-OCR-4bit` (registered as the 5-bit id) | `Free OCR.` | plain transcription |
| `mlx-community/Unlimited-OCR-6bit` | `document parsing.` | grounded layout |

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

### `--authors-eval`: the per-page repetition guard

For the OmniDocBench benchmark, `ocrduet --authors-eval` applies what each author's own
evaluation code uses, on the per-page path, and nothing else changes without it
(`OCRModelKind.authorsEvalSettings`):

- **DeepSeek-OCR:** prompt `<|grounding|>Convert the document to markdown.` (unless
  `--prompt` is given), a no-repeat n-gram guard of 40 tokens over a 90-token window with
  `<td>` and `</td>` exempt (their ids looked up in the pack's tokenizer; a tokenizer without
  them is an error), a total length of 8,192 tokens and a `gundam` tile cap of 6.
- **Unlimited-OCR:** its registered prompt, the guard 35 over 128
  (`SlidingWindowNoRepeatNGramProcessor.unlimitedOCRSingleImage()`), a total length of
  32,768 tokens and the pack's tile cap of 32.

The guard uses the engine's `SlidingWindowNoRepeatNGramProcessor`. The total length counts
prompt plus output, as the references' `max_model_len` and `max_length` do, and is enforced
by a logit processor that forces end-of-sequence when it is reached; `--max-tokens` is
refused with the flag. Without the guard, DeepSeek looped on 1 of 20 sample pages (one line
598 times, to the cap) and Unlimited on 2, so a run without it scores a different decoder
from the authors'. The resolved settings are printed on stderr as
`[ocrduet] authors-eval {…}` and written to `settings.json` in the `--out-dir` folder.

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
  larger than 640×640. Tile cap 9 for DeepSeek (`deepseekMaxNumTiles`), 32 for Unlimited
  (`unlimitedMaxNumTiles`, Python's `processing_unlimitedocr.py` default). The cap moves
  boxes: with Unlimited at cap 9 the invoice table box is `[62, 342, 932, 511]`, at cap
  32 it is `[66, 344, 932, 507]` against Python's `[68, 344, 932, 507]`. This repo uses
  32; goldens captured elsewhere at 9 do not reproduce here for that reason.
- `base` — global view only, no tiling. A single page is stretched to 640² (100 vision
  tokens: the DeepSeek-OCR paper's "Small" setting, which resizes rather than pads); a
  multi-image input, such as Unlimited's fused run, pads each page to 1024² (273 tokens a
  page). The paper's Tiny
  (512²), 1024² Base and Large single-page settings have no mode here.

**Quirks**

- It answers to Unlimited's `document parsing.` selector with plain text rather
  than erroring, so a mis-set prompt looks like success — on this repo's fixtures it
  answers with byte-identical plain text (measured above), which is exactly why the
  wrong selector survived here for weeks.
- Grounding markup exists in the vocabulary (`<|ref|>`, `<|det|>`) but the plain
  transcription mode does not emit it. **Grounding is its own mode**, selected by
  `<|grounding|>Convert the document to markdown.`, and it emits Python's shape:
  `<|ref|>label<|/ref|><|det|>[[x1, y1, x2, y2]]<|/det|>` then the region's markdown —
  double brackets, which is what `parseDetections` matches. Measured 2026-09-15 on the
  4-bit pack: six boxes on `invoice-acme` and `table-quarterly`, same count and label
  order as mlx-vlm 0.6.6 bar the first label (`sub_title` here, `title` there), boxes
  1–4 px apart; two rows of the gate assert it. On the 5-bit pack grounding degrades on
  both sides (Swift merges the heading regions to one untagged line; Python emits boxes
  with empty bodies), which is why this repo runs the 4-bit pack.
- **At engine `53b39ef`, grounding degenerated on `table-quarterly`** — `4.5% 4.5% …` to
  the token cap, no box. The later PR-473 head gives DeepSeek-OCR the `<image>\n`
  placeholder mlx-vlm uses; at `069b450` the page yields its regions, 12 lines from the
  Python reference, and the gate row passes.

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
- **Two packs, same output.** `mlx-community/Unlimited-OCR-6bit` (registered since
  2026-11-18) ships `model_type: unlimited-ocr` and a consistent weight index. The older
  `majentik/Unlimited-OCR-MLX-6bit` ships `model_type: deepseekocr` with
  `_orig_model_type: unlimited-ocr`, and its index names a shard the repo does not ship.
  On 2026-11-18 both gave byte-identical output on every Unlimited row, Swift and mlx-vlm
  0.8.0 alike.

## Unlimited-OCR-2

Fused runs use `Multi page parsing.`, 1024² base views with page markers, temperature 0,
and a 16,384-token generation cap. All pages go in one request with no repetition guard.

## Shared quirks

- **The BOS token is not in the chat template.** Python prepends it by hand inside
  the processor. Any pipeline that renders the template and tokenizes without
  special tokens must prepend it too, or both packs produce degenerate,
  image-independent output — text that ignores the image entirely. This is not
  subtle when it happens, but it is invisible in unit tests whose tokenizer stub
  supplies the token itself.
- **Unlimited's layout output does not survive the port's own parser.**
  `DeepseekOCRSpecialTokens.parseDetections(from:)` matches double brackets
  (`[[x1, y1, x2, y2]]`), which is DeepSeek-OCR's grounding shape (measured, see the
  DeepSeek section); Unlimited's `document parsing.` layout mode emits
  `<|det|>label [x1, y1, x2, y2]<|/det|>`, single brackets with the label inside, and the
  parser returns nothing on it. Two real formats; the parser covers one.
- **`Detection` keeps only coordinates.** The region label — the part that makes the
  output a layout — is discarded.

## Open questions

- What produces the spurious first line on Unlimited runs?
