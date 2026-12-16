# OCR Duet

Run **DeepSeek-OCR** and **Unlimited-OCR** on a Mac, in Swift, through
[MLX](https://github.com/ml-explore/mlx-swift): a two-pane macOS app and a command-line tool
(`ocrduet`) that read the same PDF or page images with both models, each in its native shape.

Both models run on a pending change:
[ml-explore/mlx-swift-lm#473](https://github.com/ml-explore/mlx-swift-lm/pull/473), which ports
them to mlx-swift-lm. The `ocr2-rows` branch builds against the stacked DeepSeek-OCR-2 and
Unlimited-OCR-2 contributions (see [The dependency pin](#the-dependency-pin)). The repository
is also how that change is checked: a real document app, a benchmark against the model
authors' published scores, and a gate that diffs live output against committed expected
files. When the port breaks, the gate goes red.

![The two-pane app before a document is loaded](design/two-pane/duet-empty-state.png)

## The two models, and how they differ here

Unlimited-OCR reuses the whole DeepSeek-OCR stack and swaps the decode cache for a ring
(R-SWA) cache. What differs in practice is the workflow, and the app keeps that difference
visible instead of flattening it.

| | DeepSeek-OCR | Unlimited-OCR |
|---|---|---|
| Flow | User-paced, one page at a time | Fused: the whole document in one generation |
| In the app | Pick a page, press **OCR Page N**, that page streams into its own block | Press **Start Fused** once; the left pane follows the stream |
| Session | A fresh session per page — the model's actual contract | One session per chunk of up to 28 pages |
| Crop mode | `gundam` (1024² view + 640² tiles) or `base` (one 640² view) | the same per page; fused runs read every page at 1024² `base` |
| Prompt | `Free OCR.` | `document parsing.`, or `Multi page parsing.` fused |

The prompt is a mode selector for these models, not an instruction, and each pack has its
own vocabulary of them — `Free OCR.` selects plain transcription, `document parsing.`
selects grounded layout, and a caption-style prompt asks for something else entirely. With
no `--prompt`, each model gets the selector its mlx-swift-lm registry entry declares, and
the CLI prints which one it used. The one exception is `--authors-eval`, used only by the
OmniDocBench benchmark: it applies each model's own published evaluation settings, which
for DeepSeek-OCR include the prompt `<|grounding|>Convert the document to markdown.` (see
[docs/benchmarks.md](docs/benchmarks.md#omnidocbench)).

What each model does, what Unlimited's grounded output looks like, and every quirk found
so far — including the ones that will bite you — are in
[docs/model-notes.md](docs/model-notes.md).

![DeepSeek-OCR after two user-paced pages](design/two-pane/deepseek-per-page-two-blocks.png)

![Unlimited-OCR mid-stream, left pane following the fused output](design/two-pane/unlimited-fused-mid-stream.png)

More screenshots and how each was captured: [design/two-pane/](design/two-pane/README.md).

## Requirements

- macOS 14 or later on Apple Silicon.
- A Swift 6.2 or later toolchain. Developed on Swift 6.4 (Xcode 27 beta); `Package.swift`
  declares `swift-tools-version: 6.2`, matching mlx-swift-lm.
- About 5.7 GB of disk and of download for both model packs (2.46 GB + 3.20 GB), fetched
  once. See [Where the models come from](#where-the-models-come-from) for how long that
  actually took here. A single page needs little memory; the full-book fused gate peaked
  at 13.0 GB on an M4 Max.

## Quickstart

Clone, then build:

```bash
swift build -c release
```

Run the CLI on a fixture that ships with the repo:

```bash
swift run -c release ocrduet Fixtures/sample.pdf
```

That transcribes the page with DeepSeek-OCR. To run the fused path instead:

```bash
swift run -c release ocrduet Fixtures/multipage.pdf --fused
```

Use `--follow-up` to send a second image through the same chat session with the
same prompt. The first input can be an image or a one-page PDF. The CLI prints
both responses with a `----- follow-up -----` separator. With `--check` and the
expected transcript, the run also requires turn 2 to report cached prompt tokens.

```bash
swift run -c release ocrduet Fixtures/gold/invoice-acme.png --model deepseek-ocr-2 \
    --follow-up Fixtures/gold/table-quarterly.png
```

Run the app:

```bash
swift run -c release OCRDuetApp
```

Drag a PDF into the left pane, pick a model in the toolbar, then press **OCR Page 1** for
DeepSeek-OCR or **Start Fused** for Unlimited-OCR. To skip the drag while trying things
out, pass the PDF as an argument:
`swift run -c release OCRDuetApp Fixtures/multipage.pdf`.

The first run downloads a model — gigabytes, not megabytes — so read the next section
before deciding it has hung.

## How accurate it is

Measured by hand on three public test sets at the pinned engine commit, on an Apple M4 Max
(macOS 27.2.1, Xcode 27.2, Swift 6.4.2); the method, every run, the exact commits and data
revisions, and copy-paste commands to repeat each run are in
[docs/benchmarks.md](docs/benchmarks.md).

| Test | DeepSeek-OCR | Unlimited-OCR | Published |
|---|---|---|---|
| Fox English pages, 600–1300 tokens, `base` (the paper's 100-token "Small" setting) | 93.5% | 92.4% | 95.5% (DeepSeek-OCR paper, Table 2, averaged over its buckets) |
| Fox English pages, 600–1300 tokens, `gundam` | 95.6% | 96.3% | none |
| Scanned *Alice* (1866), 192 pages, word recall, `gundam` | 99.3% | 99.0% | none |
| OmniDocBench v1.5 (1,355 pages), `gundam`, `--authors-eval`: text edit / table TEDS / TEDS-S / reading order | not run (Unlimited only) | 0.040 / 90.79 / 94.52 / 0.043 | Unlimited: 0.038 / 90.93 / 94.07 / 0.045 (Unlimited-OCR paper, Table 1) |
| OmniDocBench v1.6 (1,651 pages), the same | not run (Unlimited only) | 0.040 / 89.85 / 93.30 / 0.128 | Unlimited: 0.042 / 90.16 / 93.32 / 0.129 (Table 1) |
| OmniDocBench v1.0 (981 pages), overall edit distance, English / Chinese, `--authors-eval` | `gundam` 0.134 / 0.186 (mlx-vlm 0.8.0: 0.133 / 0.190); `base` 0.221 / 0.268 | not run (DeepSeek only) | DeepSeek: Gundam 0.127 / 0.181, Small 0.221 / 0.284 (DeepSeek-OCR paper, Table 3) |

Full-size (bf16) weights. The packs this app downloads score within a point of these, except
DeepSeek's 4-bit pack in `base` mode, about 2.5 points lower. On Fox the port scores a few
points under the paper, most on the densest pages; Fox's "precision" is the share of the
reference's distinct words the output contains. On OmniDocBench (lower edit distance and
higher TEDS are better) Unlimited-OCR matches its paper on text, tables and reading order;
on the earlier engine the 8-bit pack cost 0.2–0.6 points on tables and the app's 6-bit pack
0.6–1.1. Formula CDM, and so the paper's Overall score, is not
compared yet, and the paper does not say which mode it used (`gundam` here). DeepSeek-OCR's
`base` matches its paper's Small row on English pages and beats it on Chinese; its `gundam`
matches mlx-vlm 0.8.0, the port's reference, and both score 0.005–0.009 worse than the
paper's Gundam row ([details](docs/benchmarks.md#omnidocbench-deepseek-ocr-against-its-paper)).
On the earlier engine its 8-bit pack cost under 0.01, the app's 4-bit pack 0.02–0.07.

## Where the models come from

You do not have to fetch anything by hand. Both packs are public on the Hugging Face Hub,
and the app and the CLI download what they need on first use.

| Model | Hub id | Download |
|---|---|---|
| DeepSeek-OCR | `mlx-community/DeepSeek-OCR-4bit` | ≈2.5 GB |
| Unlimited-OCR | `mlx-community/Unlimited-OCR-6bit` | ≈3.2 GB |

Files land in the Python-compatible Hugging Face cache — `HF_HUB_CACHE`, else
`$HF_HOME/hub`, else `~/.cache/huggingface/hub` — so a pack you already pulled with
`huggingface_hub` is reused rather than fetched twice, and a second run of the app starts
straight away.

### How long the first run takes

Honestly: it depends on your connection, and the one clean-machine measurement this repo
has is not encouraging. With both caches pointed at empty temp directories,
`./scripts/gate.sh` fetched both packs in **104.6 minutes** — but the two legs disagree by
8×, 5464.6 s for DeepSeek-OCR's then-2.83 GB pack (0.52 MB/s) against 804.5 s for
Unlimited-OCR's 3.20 GB (3.98 MB/s). (That measurement was taken with the 5-bit DeepSeek
pack; the repo has since moved to the 2.46 GB 4-bit one, so the DeepSeek leg is smaller now.) Same machine, same session, back to back. That spread says the slow
leg was throttled somewhere between the Hub and here, not that 0.52 MB/s is a floor: on a
link that sustains the faster rate the whole 6 GB is about 25 minutes, and on a fast one it
is a few minutes. It is n=1 either way, so treat it as a range, not a forecast — start it
and go do something else.

The download is not silent while it happens. The CLI names the repo, the approximate size
and the cache directory, then prints progress with byte counts. The app shows a labelled
progress bar with the same numbers, and **Cancel** stops it. Everything after the first run
reads the cache and starts in seconds.

If you keep model packs somewhere of your own, resolution checks these in order:

1. An explicit directory: `--model-path <dir>` on the CLI, or the model's environment
   variable — `OCRDUET_DEEPSEEK_PATH`, `OCRDUET_UNLIMITED_PATH`. If you set one and the
   directory does not exist, the run fails instead of quietly downloading something else.
2. A plain `<org>/<name>` directory under `~/models`, which is one person's filing habit
   rather than a convention — set `OCRDUET_MODELS_DIR` to move that root, or ignore it
   entirely and let the Hub cache do the work.
3. The Hub, through the normal mlx-swift-lm `ModelConfiguration(id:)` path — which serves
   an already-cached snapshot without touching the network.

To see what a first-time user gets even though you already have the packs, add
`--from-hub`, which ignores local copies.

## How we check: the gate

`scripts/gate.sh` is the reason this repo exists. It runs every fixture in
`Fixtures/MANIFEST.json` and diffs each full generation, byte for byte, against the
committed expected file:

```bash
./scripts/gate.sh
```

Nine fixtures cover both packs, every prompt mode the branch registers or advertises, and
fused multipage:

| Fixture | Input | Model | Mode | Also asserts |
|---|---|---|---|---|
| `sample.deepseek` | `sample.pdf` | DeepSeek-OCR | `Free OCR.` | |
| `receipt-green-valley.deepseek` | `gold/receipt-green-valley.png` | DeepSeek-OCR | `Free OCR.` | |
| `invoice-acme.deepseek.grounding` | `gold/invoice-acme.png` | DeepSeek-OCR | `<\|grounding\|>Convert the document to markdown.` | `parseDetections` finds a box |
| `table-quarterly.deepseek.grounding` | `gold/table-quarterly.png` | DeepSeek-OCR | grounding | `parseDetections` finds a box |
| `sample.unlimited` | `sample.pdf` | Unlimited-OCR | `document parsing.` | |
| `invoice-acme.unlimited` | `gold/invoice-acme.png` | Unlimited-OCR | `document parsing.` | |
| `dense-policy.unlimited` | `gold/dense-policy.png` | Unlimited-OCR | `document parsing.` | |
| `multipage.unlimited-fused` | `multipage.pdf` | Unlimited-OCR | `Multi page parsing.`, fused | |
| `multipage-demo.unlimited-fused` | `gold/multipage-demo/` | Unlimited-OCR | `Multi page parsing.`, fused | |
| `sample.deepseek-ocr-2` | `sample.pdf` | DeepSeek-OCR-2 (pack row) | `Free OCR.` | |
| `sample.unlimited-ocr-2` | `sample.pdf` | Unlimited-OCR-2 (pack row) | `Multi page parsing.` | |

The last two rows cover the OCR-2 models, which the PR after 473 ports. Each names an exact
`pack` (`org/name@revision`) in the manifest. The gate runs it from the Hugging Face cache
through `--model-path` and fails the row if that revision is not cached; fetch it with
`hf download <org/name> --revision <revision>`. They need an engine with the OCR-2 port, so
they pass only on a branch that points at one.

Every row prints PASS or FAIL and a **parity** number: the line distance between the live
Swift output and the mlx-vlm 0.8.0 output (the current release, the reference the maintainer
reviews against) for the same pack and prompt, kept beside the
expected file under `Fixtures/python/`. Parity is reported so you can watch it move; it is
never gated, because Swift and Python differ by a handful of lines on every fixture (box
coordinates a few pixels apart, a heading labelled `sub_title` on one side and `title` on the
other). The fused figures are inflated: the Swift fused path runs a no-repeat n-gram guard and
mlx-vlm does not, so Python's output carries long counting runs the guard suppresses.

The gate needs both packs, so a first run downloads them (≈5.7 GB — see above). After that it
is fast: about 40 s of generation across the nine runs on an M4 Max.

All 14 rows run on the pinned engine `b6f8aec7` and reproduce their expected files byte for byte.
Nine of the original rows were re-blessed at `2821e99` (2026-12-14), when the processor moved from Core Image to
Pillow's pixels: it reads each image's RGB bytes and resizes them with Pillow's bicubic, as
mlx-vlm does. Line distance to the mlx-vlm 0.8.0 reference, before → now:
`sample.deepseek` 0 → 0, `receipt-green-valley.deepseek` 12 → 0,
`invoice-acme.unlimited` (and `.detect`) 8 → 0, `sample.unlimited` 6 → 4,
`dense-policy.unlimited` 8 → 4, `table-quarterly.deepseek.grounding` 16 → 8,
`invoice-acme.deepseek.grounding` 24 → 11, `multipage.unlimited-fused` 21 → 21,
`multipage-demo.unlimited-fused` 90 → 66. None moved away from Python. The book's word match
to its source rose from 0.9989 to 0.9991, with no differing run over 2 words.

Before that, every row was re-blessed at engine `882aad4` (2026-11-18), after the
port moved to mlx-vlm 0.8.0's prefill (2048-token chunks, then the last prompt token alone)
and its bf16 MoE gate. Line distance to the mlx-vlm 0.8.0 reference, before → now:
`sample.deepseek` 0 → 0, `receipt-green-valley.deepseek` 12 → 12,
`invoice-acme.unlimited` 10 → 8, `multipage.unlimited-fused` 21 → 21,
`multipage-demo.unlimited-fused` 90 → 90, `table-quarterly.deepseek.grounding` 16 → 16,
`sample.unlimited` 0 → 6, `dense-policy.unlimited` 6 → 8,
`invoice-acme.deepseek.grounding` 15 → 24. Three moved away from Python:
- `sample.unlimited` and `dense-policy.unlimited` have mlx-vlm's words, with boxes within 2
  units;
- `invoice-acme.deepseek.grounding` drops the invoice's last line, as it did before. A trace
  to the end of the page puts that on one step: after the `Total` line, mlx-vlm gives 0.56
  to going on and 0.44 to ending the page; the port gives an exact bf16 tie, and the
  tie-break ends the page.

The book has no differing run longer than 4 words against its source text, and its
word-sequence match is 0.943 (0.942 before).

**If another row goes red on your machine, please tell me rather than reading it as a port
bug.** The check is a byte-exact diff of the entire generation: one divergent token fails it.
The expected files were captured on an M4 Max, and nothing here claims they reproduce token
for token on other Apple Silicon — no cross-hardware run has been done. This repo's own
findings show that a change of MLX core version alone can move the output, so different
silicon plausibly can too. A red gate is therefore a report worth having, and the useful
thing to send is the `first divergence at character N` line the check prints together with
your chip and macOS version.

To re-bless one fixture after a change you can name, run `scripts/bless.sh <fixture-name>`
and say why in the commit message; a changed expected file is a recorded event, never a
silent update.

`scripts/gate-book.sh` is the slow one, the **long-document test**: the entire 92-page
*Alice in Wonderland*, generated here from the Project Gutenberg text (see
[Fixtures](#fixtures)), read by Unlimited-OCR in one chunked fused run and diffed against
blessed output. It tests stamina and "nothing changed": that a long fused generation stays on
the rails, and that the port still produces the same output. It takes about 5 minutes of
generation (485 s and 13.0 GB peak on an M4 Max). Run it before changing anything that
touches generation, caches, or the processor.

Both scripts print PASS or FAIL and exit with a status you can gate on.

The other *Alice* in this repository is the **scanned-book test** under
[How accurate it is](#how-accurate-it-is): a real 1866 printing, photographed page by page,
scored against a human-proofread transcription. That one measures accuracy on real paper,
is run by hand, and gates nothing.

## Unlimited-OCR fused runs are chunked at 28 pages

`transcribeFused` splits a document into chunks of at most 28 pages
(`OCRPipeline.fusedChunkPages`). This is not arbitrary. A fused prefill of 30–32 pages
(≈8.2k–8.75k tokens) deterministically degenerates from the first decoded token, and long
single generations drift late in the decode above ~36 pages. The band was traced to the
model's own numerics, not to the port: Python mlx-vlm on the same MLX core derails on
identical input, and every port component was individually exonerated by experiment.

Unlimited-OCR-2 sends all pages in one fused request with a 16,384-token cap and
no repetition guard. Select it with `--model unlimited-ocr-2 --fused`.

Full elimination table and repro commands:
[docs/fused-long-doc-findings.md](docs/fused-long-doc-findings.md).

## The dependency pin

`Package.swift` pins the stacked OCR-2 engine to one commit on
`jyauxi/staging/unlimited-ocr2`:

```swift
.package(
    url: "https://github.com/jyauxi/mlx-swift-lm",
    revision: "b6f8aec7fb85765809a0732f3d5d29b1ede11bc6"),
```

The pin ties the fixture gate to the exact engine under review. The app's `main` branch
tracks the earlier PR 473 contribution.

It is a `revision:` rather than a `branch:` while the PR is under review, so that
`swift package update` cannot re-resolve to a later branch head and quietly change which
port the gate is diffing. When the branch advances, bump `PR_REVISION` in
`scripts/use-dependency.sh` and re-run `scripts/use-dependency.sh fork`.

To point the build somewhere else, use the script rather than editing the line by hand:

```bash
scripts/use-dependency.sh              # show what is in use
scripts/use-dependency.sh fork         # the PR-473 branch on the fork (the default)
scripts/use-dependency.sh local ../mlx-swift-lm   # a checkout on your own machine
scripts/use-dependency.sh upstream     # ml-explore main — see the warning below
```

`local` reads the checkout's committed state, not its working tree. To iterate on an
uncommitted change, use SwiftPM's own override instead:
`swift package edit mlx-swift-lm --path ../mlx-swift-lm`, undone with
`swift package unedit mlx-swift-lm`.

`upstream` does not build today, and that is the point of the PR: `main` contains neither
OCR model, so `OCRCore` fails to compile against it. It becomes the right target once
PR 473 merges.

After any switch, run `./scripts/gate.sh` before trusting the result.

Two other details of the dependency graph, both deliberate:

- The package uses the `MLXVLM` and `MLXLMCommon` products only. The `MLXHuggingFace`
  product carries the FoundationModelsIntegration trait, which drags in
  `MLXFoundationModels` and does not build on current Xcode betas. `OCRCore` therefore
  hand-expands the two macros it needs from that product —
  `#huggingFaceTokenizerLoader()` and `#hubDownloader()` — in
  `TransformersTokenizerLoader.swift` and `HubDownloader.swift`.
- `swift test` cannot evaluate MLX tensors under SwiftPM, so anything that touches tensors
  is verified through the CLI rather than through unit tests.

## Fixtures

Everything under `Fixtures/` is generated by a committed script, so the repo owns its test
data:

- `sample.pdf` (1 page) and `multipage.pdf` (3 pages) — text written for this repo,
  drawn to PDF by `make-sample.swift` and `make-multipage.swift`.
- `alice.txt` — the body text of *Alice's Adventures in Wonderland* (Lewis Carroll, 1865),
  a public-domain work, taken from the Project Gutenberg edition with all Project
  Gutenberg boilerplate, header, and trademark text removed.
- `alice.pdf` — 92 pages, paginated from `alice.txt` by `make-book.swift`.
- `gold/` — four synthetic single-page documents (an invoice, a grocery receipt, a dense
  policy page, a quarterly sales table; invented text, original artwork, redistributable)
  and `gold/multipage-demo/`, the invoice, receipt and table again as a three-page set.
  They come from the mullev project's OCR fixture corpus, where the Python references for
  them were captured.
- `python/` — mlx-vlm 0.8.0 output for each fixture, one `.txt` and one `.meta.json`
  naming the pack, prompt, settings and input. For the PDF fixtures the reference ran on
  the very bitmaps `ocrduet --dump-pages` produced, so both sides saw the same pixels.
- `MANIFEST.json` — the list `scripts/gate.sh` and `scripts/bless.sh` read: input, model,
  prompt, fused or not, expected file, Python reference, and whether the row must yield a
  detection box.
- `expected/` — blessed model output for `--check`, produced by `scripts/bless.sh`.
  Each file opens with a short `#|` header naming the command that produced it; `--check`
  strips that leading header and diffs everything below it byte for byte. Keep the header
  if you ever re-bless a file.

  **The expected files are verbatim model output.** The gate blesses what the model
  actually emits, mistakes included, because a gate that quietly edited the output would
  stop being able to see a regression.

Regenerate any PDF by running its script, for example
`swift Fixtures/make-sample.swift Fixtures/sample.pdf`.

## License

MIT — see [LICENSE](LICENSE). Same license as mlx-swift-lm. The model packs are covered by
their own licenses on the Hub.

The accuracy benchmarks commit no dataset content, only scores. They download the Fox
benchmark (Liu et al., CC BY-NC-SA 4.0), the scanned *Alice* with its transcription by
Wikisource contributors (CC BY-SA 4.0), and OmniDocBench (Ouyang et al.; its data is for
research purposes only and not for commercial use, its scoring toolkit Apache-2.0,
downloaded, not vendored); credits are in
[docs/benchmarks.md](docs/benchmarks.md#credits).
