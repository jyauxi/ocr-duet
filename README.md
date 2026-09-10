# OCR Duet

A two-pane macOS app and a CLI that run **two OCR models side by side** on the same PDF:
DeepSeek-OCR and Unlimited-OCR, each in its native shape.

The repo exists for one reason: to let you check that
[ml-explore/mlx-swift-lm#473](https://github.com/ml-explore/mlx-swift-lm/pull/473) works.
That PR ports both models to mlx-swift-lm. This is a real consumer of the branch — a
document app, not a test harness — plus a one-command gate that diffs live output against
committed expected files. When the port breaks, the gate goes red.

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
| Crop mode | `gundam` (1024² view + 640² tiles) or `base` | `base` by definition |
| Prompt | `Free OCR.` | `document parsing.`, or `Multi page parsing.` fused |

The prompt is a mode selector for these models, not an instruction, and each pack has its
own vocabulary of them — `Free OCR.` selects plain transcription, `document parsing.`
selects grounded layout, and a caption-style prompt asks for something else entirely. With
no `--prompt`, each model gets the selector its mlx-swift-lm registry entry declares, and
the CLI prints which one it used.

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
- About 6 GB of disk and of download for both model packs (2.83 GB + 3.20 GB), fetched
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

## Where the models come from

You do not have to fetch anything by hand. Both packs are public on the Hugging Face Hub,
and the app and the CLI download what they need on first use.

| Model | Hub id | Download |
|---|---|---|
| DeepSeek-OCR | `mlx-community/DeepSeek-OCR-5bit` | ≈2.8 GB |
| Unlimited-OCR | `majentik/Unlimited-OCR-MLX-6bit` | ≈3.2 GB |

Files land in the Python-compatible Hugging Face cache — `HF_HUB_CACHE`, else
`$HF_HOME/hub`, else `~/.cache/huggingface/hub` — so a pack you already pulled with
`huggingface_hub` is reused rather than fetched twice, and a second run of the app starts
straight away.

### How long the first run takes

Honestly: it depends on your connection, and the one clean-machine measurement this repo
has is not encouraging. With both caches pointed at empty temp directories,
`./scripts/gate.sh` fetched both packs in **104.6 minutes** — but the two legs disagree by
8×, 5464.6 s for DeepSeek-OCR's 2.83 GB (0.52 MB/s) against 804.5 s for Unlimited-OCR's
3.20 GB (3.98 MB/s). Same machine, same session, back to back. That spread says the slow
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

## The gate

`scripts/gate.sh` is the reason this repo exists. It runs every path the demo exercises
and diffs the full output against committed expected files:

```bash
./scripts/gate.sh
```

Exit 0 means the pinned branch still transcribes correctly on all three paths — per-page
with both models on `Fixtures/sample.pdf`, and fused with Unlimited-OCR on
`Fixtures/multipage.pdf`. It uses both models, so a first run downloads both packs
(≈6 GB — see above). After that it is fast: 4.3 s of generation across the three runs on
an M4 Max.

**If it goes red on your machine, please tell me rather than reading it as a port bug.**
The check is a byte-exact diff of the entire generation: one divergent token fails it. The
expected files were captured on an M4 Max, and nothing here claims they reproduce token for
token on other Apple Silicon — no cross-hardware run has been done. This repo's own
findings show that a change of MLX core version alone can move the output, so different
silicon plausibly can too. A red gate is therefore a report worth having, and the useful
thing to send is the `first divergence at character N` line the check prints together with
your chip and macOS version.

`scripts/gate-book.sh` is the slow one: the entire 92-page *Alice in Wonderland* through
chunked fused generation, diffed against blessed output. It takes about 5 minutes of
generation (485 s and 13.0 GB peak on an M4 Max). Run it before changing anything that
touches generation, caches, or the processor.

Both scripts print PASS or FAIL and exit with a status you can gate on.

## Fused runs are chunked at 28 pages

`transcribeFused` splits a document into chunks of at most 28 pages
(`OCRPipeline.fusedChunkPages`). This is not arbitrary. A fused prefill of 30–32 pages
(≈8.2k–8.75k tokens) deterministically degenerates from the first decoded token, and long
single generations drift late in the decode above ~36 pages. The band was traced to the
model's own numerics, not to the port: Python mlx-vlm on the same MLX core derails on
identical input, and every port component was individually exonerated by experiment.

Full elimination table and repro commands:
[docs/fused-long-doc-findings.md](docs/fused-long-doc-findings.md).

## The dependency pin

`Package.swift` pins mlx-swift-lm to one exact commit on the PR-473 branch
`feature/deepseek-unlimited-ocr`:

```swift
.package(
    url: "https://github.com/jyauxi/mlx-swift-lm",
    revision: "53b39efe869278766141e2f0c64a64a434dfdc49"),
```

That pin is the point. Neither model exists in mlx-swift-lm `main` yet, so this app can
only run against the branch under review. Garbage output here is a signal about the
branch, not a demo bug to paper over — it caught a BOS regression once. When the PR merges
upstream, the pin moves to `https://github.com/ml-explore/mlx-swift-lm`.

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
- `expected/` — blessed model output for `--check`, produced by the runs the gates repeat.
  Each file opens with a short `#|` header naming the command that produced it; `--check`
  strips that leading header and diffs everything below it byte for byte. Keep the header
  if you ever re-bless a file.

  **The Unlimited-OCR files are verbatim model output, hallucination included.** All three
  open with a line that is not on the page — `2014年1月1日`, `2013-10-20 10:00 AM`, `2.2.2`.
  That is a deterministic quirk of the model, not of the port and not of the fixture; each
  file's header says so, and [docs/model-notes.md](docs/model-notes.md) has the detail. The
  gate blesses what the model actually emits, because a gate that quietly edited the output
  would stop being able to see a regression.

Regenerate any PDF by running its script, for example
`swift Fixtures/make-sample.swift Fixtures/sample.pdf`.

## License

MIT — see [LICENSE](LICENSE). Same license as mlx-swift-lm. The model packs are covered by
their own licenses on the Hub.
