# STATE — ocr-duet

<!-- Single source of truth for this project. No line cap: never cut an item to save space.
     Agents: read this file before proposing or implementing ANYTHING.
     Update in the same commit as the work it describes. -->

## Now

- **Public since 2026-09-10:** https://github.com/jyauxi/ocr-duet (default branch `main`).
  The repo's job is to let a PR-473 reviewer clone it and check the branch, so every
  document here is written for a stranger, not for this machine.

- **Pin:** `https://github.com/jyauxi/mlx-swift-lm` at
  `revision: 2821e9972b08cfd6e216ae3a7891c141fe70efe4` — the fork's staging head for PR 473
  review round 2: round 1's commits rebased on upstream `main` `191bdfa`, plus `b869231`,
  `0f65f4f`, `124054c`, `220702a`, `e9d2336` and `2821e99`; the PR branch moves to it when
  round 2 is sent. Held by
  revision, not branch, while the PR is under review. Bump `PR_REVISION` in
  `scripts/use-dependency.sh` to advance it.

- **One gate, ten fixture rows (2026-09-15; the tenth since 2026-09-23).** `./scripts/gate.sh` reads
  `Fixtures/MANIFEST.json`: both packs, every registered prompt mode, DeepSeek grounding
  with `parseDetections` asserted, fused multipage; byte-exact against
  `Fixtures/expected/`, line distance to the mlx-vlm 0.8.0 reference in `Fixtures/python/`
  printed beside each row. Plan: [one-gate](plans/one-gate.md). **At the pin `2821e99`
  the gate is 10 PASS / 0 SKIP and the book scan passes, against files re-blessed at that
  engine (2026-12-14), when the processor moved to Pillow's pixels.** The README lists each row's distance. The
  Unlimited rows run `mlx-community/Unlimited-OCR-6bit`, the engine's registered pack.

- **Tests and merging (2026-11-17).** `swift test` runs `Tests/OCRCoreTests` (non-tensor
  rules: model resolution, prompts, documents, the `--check` comparison) and
  `Tests/OCRDuetCommandTests` (the CLI's flag rules);
  `scripts/tests/` covers the gate's Python helpers. `scripts/merge.sh <branch>` is the only
  way `main` moves (`merge-gate.toml`): docs run nothing, code runs `unit` and `duet-gate`,
  a `Package.swift` or `Package.resolved` change adds the book scan, as does `--release-lanes`.

- **Accuracy benchmarks (2026-12-10), run by hand, not a gate.** `bench/` fetches Fox
  (English pages) and the Wikisource scan of the 1866 *Alice*, runs `ocrduet --out-dir`
  page by page (resumable) and scores with `bench/score.py`; results in `bench/results/`,
  method and tables in [docs/benchmarks.md](docs/benchmarks.md). At `2821e99` (2026-12-15): DeepSeek-OCR
  `base` on Fox's 600–1300-token pages 93.5% against the paper's 95.5% (Table 2, Small);
  `gundam` 95.6% (DeepSeek) and 96.3% (Unlimited); scanned Alice word recall 99.3% and 99.0%.
  8-bit costs nothing; DeepSeek 4-bit costs 2.4 points in `base`, 0.5 in `gundam`.
  **OmniDocBench (2026-12-11):** `bench/run.sh omnidocbench|omnidocbench-v1.0` runs each
  model with its authors' evaluation settings (`ocrduet --authors-eval`) and `bench/score.py`
  drives the official toolkit at pinned commits. Unlimited-OCR bf16 `gundam` at `2821e99`
  (2026-12-15): v1.5 text edit 0.040, TEDS 90.79, TEDS-S 94.52, order 0.043 (paper 0.038 /
  90.93 / 94.07 / 0.045); v1.6 0.040 / 89.85 / 93.30 / 0.128 (paper 0.042 / 90.16 / 93.32 /
  0.129); 8-bit and 6-bit also run. DeepSeek-OCR bf16 on v1.0 at `2821e99` (2026-12-14), overall edit English / Chinese:
  `base` 0.221 / 0.268 (paper Small 0.221 / 0.284), `gundam` 0.134 / 0.186 (mlx-vlm 0.8.0
  0.133 / 0.190, paper Gundam 0.127 / 0.181); the 8-bit, 6-bit and 4-bit runs are from
  `a07b5fe`.
  **MPDocBench-Parse (2026-12-17):** `bench/run.sh mpdocbench` reads each document whole
  (Unlimited: fused chunks; DeepSeek: page by page) and `bench/score.py mpdocbench` runs the
  pinned Qwen-Doc evaluator. Unlimited-OCR bf16 at `2821e99`, 409 of 420 documents: text edit
  0.176, table TEDS 75.37, figure F1 49.33, reading order 0.199, heading TEDS 15.41 (published
  0.167 / 73.51 / 53.19 / 0.204 / 31.58); the two cross-page columns are unsupported (the model
  writes no `<MERGE>` marker); 25 documents cut short.

- DeepSeek-OCR runs `mlx-community/DeepSeek-OCR-4bit` (2.46 GB) since 2026-09-15; the
  mode selector still comes from the branch's registered 5-bit id (`registryID`).

## Next

- When PR 473's branch advances: bump `PR_REVISION` to the pushed head, re-run the gate and
  the book scan, update the docs that name the pin, and merge.
- App screenshots in `design/two-pane/` predate the 4-bit pack switch; the only visible
  change is the "5bit" in the per-page block label. Re-capture when the app is next
  relaunched for another reason.
- Roadmap, benchmarks stage 3: formula CDM on OmniDocBench. Needs a CDM environment: the
  toolkit's image with the container store moved to the external SSD, or a native TeX Live
  and ImageMagick 7; then Unlimited's FormulaCDM and Overall can be set beside its paper.
- After PR 473 merges upstream: repoint Package.swift at ml-explore/mlx-swift-lm main,
  delete the hard-invariant section in CLAUDE.md.

## Known gaps

- `scripts/merge.sh` needs the maintainer's merge engine (`merge-gate`), which is not part of
  this repository; the app, CLI and gate do not need it. (2026-11-17)
- MPDocBench-Parse scores 409 of 420 documents: the 11 SlideVQA ones (84 pages) are gated on
  Hugging Face and need an account that accepted the dataset's terms. Sign in, run
  `bench/fetch.py mpdocbench`, then start each MPDocBench run anew (a run scores only the pages it
  recorded). Their parquet files are pinned by dataset revision and size only (checksums are
  hidden from anonymous callers), and their pages are re-encoded as JPEG by Pillow, so the bytes
  can differ between Pillow versions; each run records the bytes it read. (2026-12-17)
- Benchmark provenance edges (2026-12-17 review): `executable_sha256` covers the `ocrduet` binary,
  not the resource bundles beside it (MLX's metallib); a build under `swift package edit` records
  the engine commit from `Package.resolved`, not the edited engine; MPDocBench page images are
  checked against the run's own record, not a pinned per-page digest (the ZIP is pinned).
  (2026-12-17)
- `ocrduet --count-tokens` escapes literal CR/LF characters inside the tokenizer's Split
  regexes before loading, because swift-transformers drops them (Fox token counts were off
  until it did). The model's own tokenizer is not patched; whether any prompt here contains
  a character those patterns would split on was not checked. (2026-12-10)
- Benchmark speed: estimated at about 3 s a page before the runs; measured 3–8 s a Fox page alone on the
  machine, more when two runs share it. Not tuned. (2026-12-10)
- `--out-dir` and `--count-tokens` edges left open (2026-12-10 review): a resumed benchmark
  run records only its first `ocrduet_commit`; two images with one name and different
  extensions share one page file; a page another run published first is kept and this
  run's text is dropped; `--count-tokens` ignores `--dump-pages`, `--mode` and `--prompt`
  instead of refusing them. (2026-12-10)
- The benchmark pages are scored by our reading of Fox's script and of the Wikisource
  templates; Fox's ground truth and the paper's output format do not fully match, so its
  numbers and ours both understate the models. (2026-12-10)
- OmniDocBench speed: no run had the machine to itself (an Android emulator, other runs'
  scoring and other projects' builds beside them), so no time is clean; DeepSeek `base` runs
  took 1.7 to 4.9 hours (not the 1.5 estimated), most of it on newspaper pages that repeat
  to the length limit; scoring takes 2–3 minutes for a v1.0 run, 74 minutes to 2.7 hours for an Unlimited
  run. A scoring run cut short leaves a `score-*` folder in its run folder; the next scoring
  run makes a fresh one. (2026-12-12)
- OmniDocBench: parity with the authors' runs is unverified (settings copied from their
  released code; neither paper prints them all), the Unlimited paper does not state its mode
  (`gundam` used), and DeepSeek's use of v1.0 is inferred. (2026-12-11)
- OmniDocBench: formula CDM, and so Unlimited's Overall, is not scored (Roadmap stage 3); the
  v1.5 toolkit does not report timeout fallbacks (`timeout_fallback_counts` is null). (2026-12-11)
- `--authors-eval` edges left open (2026-12-11 review, kept out so `Sources/` stays as the
  paused 6-bit run was made): `--check` is not refused with it; `transcribePages` takes the
  prompt from `authorsEval` over its own `prompt` argument; `bench/score.py` leaves each
  scoring's `score-<version>-*` folder (a toolkit copy and predictions) in the run folder.
  (2026-12-11)
- OmniDocBench resume edges from the second review (Codex, 2026-12-11), left open: a checkout
  using `swift package edit mlx-swift-lm` builds the edited engine while `run.json` records
  `Package.resolved`'s revision; two runs started at the same moment into one new run folder
  can both write `run.json`; `ocrduet --out-dir` without `--authors-eval` into an
  authors-eval run folder is not refused. Run each benchmark command alone from a plain
  checkout. (2026-12-11)

## Done

<!-- One line each, newest first. Entries are kept, not deleted for space. -->

- 2026-12-15 — **Full-size OmniDocBench runs made again at `2821e99`**: DeepSeek `gundam`
  now matches mlx-vlm 0.8.0 (0.134 / 0.186 against 0.133 / 0.190, was 0.137 / 0.209), `base`
  0.221 / 0.268 (was 0.222 / 0.285); Unlimited's tables reach its paper (v1.6 TEDS 89.85,
  was 89.41). Fox and Alice full-size at `2821e99` moved by under a point (DeepSeek Fox
  `base` 93.0% → 93.5%); the DeepSeek `gundam` gap investigated on 2026-12-13 is closed.
- 2026-12-14 — **Pin moved to `2821e99`, every changed row re-blessed**: the processor reads
  each image's RGB bytes and resizes with Pillow's bicubic, as mlx-vlm does, instead of Core
  Image. Every row's distance to mlx-vlm 0.8.0 fell or held; three rows now match it. The
  book's match to its source rose (0.9989 → 0.9991). The benchmarks are being rerun on it.

- 2026-12-13 — **Pin moved to `e9d2336`**: round 2 rebased on upstream `main` `191bdfa`; the
  shared antialiased bicubic weights move next to upstream's resize filters. Gate 10 PASS /
  0 SKIP and the book scan byte-identical to the files at `a07b5fe`, so every benchmark
  stands. A pin change now runs `book-gate` in the merge (`fea8334`).

- 2026-12-12 — **OmniDocBench complete**: the seven remaining runs made and scored (Unlimited
  6-bit `gundam`; DeepSeek bf16, 8-bit and 4-bit in `gundam` and `base`, v1.0). DeepSeek
  `base` matches its paper's Small row; `gundam` sits 0.010–0.028 under its Gundam row.
  docs/benchmarks.md and the README carry every number. Engine and `Sources/` unchanged.
- 2026-12-10 — **Pin moved to `a07b5fe`**: `base` stretches a single page to 640² as the
  reference does, instead of letterboxing it; found by the Fox benchmark. Fox `base` reruns
  for all six packs (DeepSeek bf16 91.8% → 93.0%). Gate 10 PASS / 0 SKIP and the book scan
  pass, byte-identical; no row is re-blessed.
- 2026-12-10 — **Accuracy benchmarks.** `ocrduet --out-dir` (one file per page, temp file
  then rename, resume by skipping finished pages) and `--count-tokens`; `bench/fetch.py`,
  `bench/run.sh`, `bench/score.py` with unit tests; Fox and scanned-Alice results for both
  models at bf16, 8-bit and the app's packs; README leads with how to run and how accurate
  it is. Gate and book scan unchanged.
- 2026-12-10 — **Pin moved to `4de96de`**, PR 473's review round 2 head (two fixes on top of
  `9931c80`: sanitize drops per-expert keys once stacked; the ring cache's restore uses the
  shared prompt-cache checks). Gate 10 PASS / 0 SKIP and the book scan pass, byte-identical;
  no row is re-blessed.
- 2026-12-06 — **Pin moved to `9931c80`**, PR 473's review round 1 head (mlx-swift 0.33.0).
  Gate 10 PASS / 0 SKIP and the book scan pass, byte-identical to the files blessed at
  `882aad4`; both former skips run. The Unlimited rows and references use
  `mlx-community/Unlimited-OCR-6bit`. The standalone gold harness in mlx-swift-lm's
  evidence tree is deleted, so the [one-gate](plans/one-gate.md) plan is done.

- 2026-09-15 — **One gate.** Three overlapping oracles (engine unit tests, mullev's gold
  harness, this gate) all ran the model on an image and compared bytes; this one is the
  application, so the others fold into it. `OCRDocument` reads PDFs, image files (by URL,
  as the goldens were captured) and directories of image pages; `--require-detections`
  asserts the port's `parseDetections` on grounding output; `--dump-pages` writes the
  bitmaps a Python reference must run on. Nine manifest fixtures with Python references
  beside them, `scripts/bless.sh` for deliberate re-blessing. **Measured on the way:**
  (1) the harness ran Unlimited at DeepSeek's tile cap 9, Python and this app use 32 — the
  invoice table-box divergence recorded since July is the cap, not a port bug; the two
  single-image mullev goldens do not reproduce here for that reason, `multipage-demo`
  does, byte for byte. (2) DeepSeek grounding works end to end on the 4-bit pack, six
  boxes matching Python's count and order, no byte parity; the 5-bit pack degrades it on
  both sides, so the pack moved to 4-bit and `sample.deepseek.txt` was regenerated (same
  words, sentences joined per paragraph). (3) At the pin, grounding on `table-quarterly`
  degenerates; at the unpushed PR-473 head it does not — the placeholder fix on a real
  page. Verified: gate at the pin 8/9 PASS with the one red row named above, exit 1;
  gate at the unpushed head through `swift package edit`: every Unlimited row and
  `sample.deepseek` byte-identical, the two other DeepSeek rows moved with the prompt
  shape. **Not done:** harness not yet deleted (waits for the pin bump), screenshots not
  re-captured, `gate-book.sh` not re-run (nothing on its path changed: PDF rendering and
  the fused path are byte-identical on `multipage.pdf`).

- 2026-09-10 — **Publication-safety pass complete: 8 of 8 items done, none partial.**
  Worked from `plans/pr473-blindspot-fixes.md` §3 in mlx-swift-lm (findings M8, S1–S5 and
  the two optional ocr-duet items). Done, one commit each: orphaned `7ee04c6` citations
  repointed at `53b39ef`; STATE "Now" reconciled; CLAUDE.md's never-publish rule replaced;
  `Package.swift` pinned by revision; the prompt defaulted per model from the registry and
  **measured**; the expected files annotated; README honest about the ≈6 GB first run and
  the byte-exact gate; `design/two-pane/README.md` off the host-only helper script. Also
  corrected an app source comment that repeated the README's old "minutes" claim about a
  gigabyte download. **Verified after all of it:** `./scripts/gate.sh` exit 0 captured
  directly, 3/3 PASS; `./scripts/gate-book.sh` exit 0, 92 pages / 206162 characters /
  535.4 s, byte-identical to the annotated golden — which is also the live proof that
  `#|`-header stripping works on the real gate, not just on a scratch comparison.
  **Not done, and why:** (1) the goldens have still never been produced on anything but
  an M4 Max — no second machine to run them on, so README states the gap and asks for a
  report instead of claiming reproducibility; (2) the first-run download figure is still
  n=1 (104.6 min, 8× spread between legs) — a second clean-machine run would cost another
  ~2 hours of download for one more sample, so README gives a range and says n=1;
  (3) the DeepSeek prompt measurement covers 4 pages of this repo's own synthetic text,
  so it shows the selectors agree here and is not evidence about scans, tables or
  non-Latin pages; (4) the app was not relaunched for fresh screenshots — the prompt
  change is byte-neutral on these fixtures, measured, so the committed captures are still
  accurate; (5) the plan file itself is in mlx-swift-lm and stays `active` for its
  sections 1, 2 and 4, which are not this repo's work. Nothing pushed.

- 2026-09-10 — **Nothing tracked points at a path that exists only on this machine.**
  `design/two-pane/README.md` told readers to reproduce the screenshots with
  `~/.claude/scripts/ui-shot.sh`, which ships with nobody's clone; it now gives
  `screencapture -o -w shot.png`, which is on every Mac (both flags confirmed against
  `screencapture -h`). Also dropped the "(global CLAUDE.md rule)" aside a reader cannot
  follow, replaced CLAUDE.md's pointer to a host-local skill with the fact it stood for
  (SwiftPM's test bundle carries no MLX metallib), and took the username out of the one
  Done line that recorded the old `file://` pin. Swept with
  `git ls-files -z | xargs -0 /usr/bin/grep -n 'johnauxillos\|~/.claude\|/Users/'` — the
  only hit left is the rule in CLAUDE.md that forbids them.

- 2026-09-10 — **README stops saying "minutes" about a 6 GB first run.** It now states the
  download size (2.83 + 3.20 GB) in Requirements and gives the only clean-machine number
  this repo has, with its spread rather than a tidy average: 104.6 minutes total, but
  5464.6 s for 2.83 GB (0.52 MB/s) against 804.5 s for 3.20 GB (3.98 MB/s) back to back on
  the same machine — an 8× gap that reads as throttling on the slow leg, not a floor, so
  the text gives a range (a few minutes to ~1.75 hours) and says it is n=1. The gate
  section now also says the check is a byte-exact diff of the whole generation, that the
  expected files came off an M4 Max, that no cross-hardware run has been done, and that a
  red gate elsewhere is a report worth sending (with the `first divergence at character N`
  line) rather than a port indictment.

- 2026-09-10 — **The expected files say what they are.** All three
  `Fixtures/expected/*.unlimited*.txt` goldens opened with a fabricated first line
  (`2014年1月1日`, `2013-10-20 10:00 AM`, `2.2.2`) checked in as ground truth, with the
  explanation only in docs/model-notes.md — a reader who opened a golden first was
  misled. Each of the four expected files now carries a leading `#|` header naming the
  command that produced it, and the three Unlimited ones spell out that the first line is
  the model's, not the page's. `--check` strips a leading run of `#|` lines before the
  diff (`OCRDuetCommand.strippingAnnotations`); only the leading run, so a `#|` inside real
  output still counts. Verified: stripping each annotated file reproduces the previous
  committed bytes exactly, all 4/4 (`cmp` against `git show HEAD:…`), and
  `./scripts/gate.sh` exit 0 captured directly, 3/3 PASS. README and model-notes point at
  the convention.

- 2026-09-10 — **Each model now runs its own registered mode selector**, and the effect
  was measured rather than assumed. The CLI sent `document parsing.` to whichever model was
  selected, so the canary's DeepSeek-OCR leg ran outside the mode PR 473 registers for it
  (`Free OCR.`). `OCRModelKind.registeredDefaultPrompt` now reads
  `VLMModelFactory.shared.configuration(id:).defaultPrompt`, `OCRPipeline.transcribe` takes
  `prompt: String? = nil` and resolves it there — so the app gets the fix too, not just the
  CLI — and `--prompt` still overrides. The CLI prints the selector it used, so a gate log
  records which mode produced which output. **Measured (docs/model-notes.md):** DeepSeek
  output is byte-identical under both selectors on both fixtures — `sample.pdf` 390 chars,
  sha256 `99787a05…` for each and equal to the committed golden; `multipage.pdf` 596 bytes,
  `cmp` exit 0. So this is a correctness fix, not a quality fix, and **no fixture was
  regenerated**: `./scripts/gate.sh` exit 0 captured directly, 3/3 PASS, goldens untouched.
  The null result is four pages of clean synthetic text and says nothing about scans,
  tables or non-Latin pages. `--prompt` override re-verified (`--model deepseek --prompt
  "document parsing." --check` exit 0).

- 2026-09-10 — **Dependency pinned by revision, not branch.** `Package.swift` said
  `branch: "feature/deepseek-unlimited-ocr"`, so any `swift package update` re-resolved to
  whatever the branch head was that day — a fresh clone was reproducible, an updated clone
  was not, and this repo's whole claim is that a named port produced a named output.
  Now `revision: "53b39efe869278766141e2f0c64a64a434dfdc49"`; `Package.resolved` records
  the revision with no branch, so the pin cannot drift. `scripts/use-dependency.sh` grew
  `PR_REVISION` and now writes `revision:` for `fork` and `branch:` for `local`/`upstream`
  (its `sed` moved off the `|` delimiter so the alternation parses); all three rewrites
  exercised against a scratch copy of the manifest. README and the CLAUDE.md hard
  invariant restated, including the now-false "new commits are picked up by
  `swift package update`". Verified: `swift package update mlx-swift-lm` exit 0,
  `./scripts/gate.sh` exit 0 captured directly, 3/3 PASS byte-identical.

- 2026-09-10 — CLAUDE.md's "Local-only repo. Never `git push`, and never create the GitHub
  remote" rule replaced by a **Published** section, because the repo it governs has been
  public since earlier the same day and a reviewer is being invited to clone it. The rule
  that survives is the real one: write every tracked file for a machine that is not this
  one, and do not cite a commit the fork cannot serve. The dependency hard invariant is
  untouched — the pin tracks the PR-473 branch while the PR is open, and garbage output
  here is canary signal, not a demo bug. Also dropped the one remaining personal name from
  the model-resolution bullet (README.md already used the neutral phrasing).

- 2026-09-10 — STATE "Now" reconciled to one truth. Two adjacent bullets had told
  different stories about the same pin (one reported the canary green at the pre-reword
  head, the other that the pin resolved `53b39ef`), and "Publication prep — all four
  blockers cleared" still read as pending work on a repo that was already public. Now
  states three facts once each: published, pinned, green. Two spent placeholder bullets
  removed from Next.

- 2026-09-10 — **Every `7ee04c6` citation repointed at `53b39ef`.** The pre-push local
  head `7ee04c6` was orphaned when the branch was reworded: `git merge-base --is-ancestor
  7ee04c6 53b39ef` is false and no remote ref reaches it, so `git show 7ee04c6` on the fork
  returns `unknown revision` — a reader following any of those citations got nothing. Swept
  eight tracked files with `/usr/bin/grep` (the inline shims skip gitignored paths):
  `Sources/OCRCore/{OCRCore,HubDownloader,TransformersTokenizerLoader}.swift`,
  `design/two-pane/README.md`, `docs/fused-long-doc-findings.md`, `plans/fused-unlimited.md`,
  `plans/two-pane-demo.md`, this file. Three Done lines that recorded a pre-reword local
  state now say so in words rather than naming a SHA, because `53b39ef` did not exist on
  those dates. `/usr/bin/grep -rn 7ee04c6` over the tracked tree now returns nothing.

- 2026-09-10 — **Published: https://github.com/jyauxi/ocr-duet** (public, default branch
  `main`, `origin` set, local and remote in sync). Gated on green: clean-machine gate 3/3
  PASS and the post-fix gate exit 0. Pre-publication sweep found nothing to redact — no
  secrets, no machine-specific paths in tracked files beyond one STATE line recording what
  the pin used to be, every commit authored as `jyauxi@users.noreply.github.com`, all
  README link targets present, largest tracked file 368 KB.

- 2026-09-10 — **Clean-machine run: the demo works for someone who is not John.**
  `OCRDUET_MODELS_DIR` and `HF_HUB_CACHE` pointed at empty temp dirs, so neither `~/models`
  nor the real HF cache could serve anything, and `./scripts/gate.sh` had to fetch both
  packs from the Hub. Exit 0 captured directly, 3/3 checks PASS with byte-identical output
  against the committed expected files. Timings tell the story: DeepSeek-OCR downloaded +
  loaded in 5464.6s (2.83 GB), Unlimited-OCR in 804.5s (3.2 GB), and the third run hit the
  now-warm cache — `using cached majentik/…`, loaded in 2.9s. This closes the
  download-to-completion gap that stood all session. 5.6 GB of temp cache deleted after.

- 2026-09-10 — Byte counter in the download UI fixed; the clean run caught it. The display
  read `0.01 GB of 2.83 GB` for an hour while the bar climbed to 48%, because
  swift-huggingface attaches one child `Progress` per file to a parent: the parent's
  `fractionCompleted` tracks bytes in flight, but its `completedUnitCount` only advances as
  whole files land, so a 2.8 GB weights file reads as zero until it finishes. `OCRLoadEvent`
  now carries `fraction` + `totalBytes` only and both frontends derive bytes as
  `fraction × total`. Verified live: `download 18% (0.51 GB of 2.83 GB)`, and the app
  screenshot re-captured showing `0.31 GB of 3.20 GB`. Also fixed the CLI claiming
  "loaded … in 5464.6s" for what was 91 minutes of downloading — it now says
  "downloaded + loaded" when a fetch happened.

- 2026-09-10 — [docs/model-notes.md](docs/model-notes.md): per-model research notes — modes
  and what each prompt selects, Unlimited's grounded `<|det|>label [x1,y1,x2,y2]<|/det|>`
  output (689 detections across the fixtures; labels text/title/header/footer), and the
  quirks: the fused 30–32-page band, the missing BOS token in the chat template, the
  spurious first line on every Unlimited run, the pack's stale safetensors index, and a
  `parseDetections` bracket-format mismatch that makes the port's own parser return nothing
  on this output. Also records that the CLI sends one prompt to both models instead of each
  pack's registry default.
- 2026-09-10 — Model resolution and download feedback reworked after John pushed back on
  two things. (1) `~/models` was being presented as the default; it is his filing habit,
  not a convention. It stays as a fast path but is now a documented, overridable
  convenience (`$OCRDUET_MODELS_DIR`), and README leads with "you do not have to fetch
  anything by hand" — the Hub path serves an already-cached snapshot without network.
  (2) Download feedback is now real: `OCRLoadEvent` distinguishes a cached snapshot from a
  fetch and carries byte counts, the CLI prints `download 12% (0.38 GB of 3.20 GB)`, and
  the app shows a determinate bar with the same numbers plus "First run only — the model
  is cached for next time. Cancel stops it." The cached-snapshot check is looser than the
  downloader's own, so real progress overrides the announcement rather than leaving a
  spinner up during an unexpected fetch. Verified: gate.sh exit 0 (3/3 PASS); local-pack,
  `$OCRDUET_MODELS_DIR`-redirect and stubbed-cache branches each exercised through the
  CLI; app screenshot `design/two-pane/unlimited-download-progress.png` captured against a
  live Hub download (3.20 GB total reported, matching the ≈3.2 GB estimate). Cancel
  verified at source level, not by clicking: swift-huggingface wraps its URLSession task in
  `withTaskCancellationHandler { … } onCancel: { task.cancel() }`.

- 2026-09-10 — PR-473 branch pushed to the fork and the pin swapped to it. 27 commits
  fast-forwarded `jyauxi/mlx-swift-lm feature/deepseek-unlimited-ocr` from `f40db6a` to
  `53b39ef` (the 12 fix commits plus an upstream catch-up merge); this updates open PR
  #473. Package.swift then moved off a local `file://` URL to
  `https://github.com/jyauxi/mlx-swift-lm`, resolving `53b39ef` from GitHub — so the
  demo now pins exactly what a reviewer clones. Verified: `./scripts/gate.sh` exit 0
  captured directly against the fork-resolved graph, all three paths PASS with unchanged
  expected files. The CLAUDE.md publication TODO is spent and removed. Repo branch
  renamed `master` → `main`. Nothing pushed from ocr-duet; no GitHub repo created.

- 2026-09-10 — `scripts/use-dependency.sh <fork|local [path]|upstream>` switches the
  mlx-swift-lm source without hand-editing Package.swift, verifies the manifest still
  parses (restoring it if not), re-resolves, and prints the resolved revision. `local`
  reads committed state; the working-tree option is `swift package edit mlx-swift-lm
  --path ../mlx-swift-lm`, documented alongside. `upstream` warns that it cannot compile:
  ml-explore `main` has neither OCR model nor the n-gram guard (checked against
  `upstream/main`, not assumed), which is the PR's whole point.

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
  Package.resolved byte-identical, so the branch pin still resolved the local head of
  the day; both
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
  resolves the PR-473 branch head, MLXVLM builds, MLXFoundationModels not in the graph.
- 2026-09-08 — Repo scaffolded: conventions files, plan, Package.swift pinned to the local
  PR-473 branch (12-commit fixed head).

## Dropped

<!-- Abandoned directions: one line + why. THE ZOMBIE-KILLER. -->

- Reusing mullev as the PR-branch canary — mullev pins an older fork revision by design
  (its STATE: "rebase the fork when newer VLMs matter — not in v1").
