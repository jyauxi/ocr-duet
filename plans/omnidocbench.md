---
status: approved
---

# Plan — accuracy benchmarks stage 2: OmniDocBench, against the authors' published scores

## 1. Outcome

`docs/benchmarks.md` and the README gain OmniDocBench, the document-parsing benchmark (text,
tables, formulas and reading order on 1,651 real pages) where both model authors publish
scores. Afterwards the owner can:

- Run `python3 bench/fetch.py omnidocbench` on a clean clone and get, under
  `$OCRDUET_BENCH_DIR`, the OmniDocBench pages and ground truth for v1.0, v1.5 and v1.6 at
  pinned Hugging Face revisions (every file checked against a committed sha256), plus the
  official OmniDocBench scoring toolkit at three pinned commits, each installed into its own
  Python 3.10 environment from exact version pins.
- Run `bench/run.sh omnidocbench unlimited <org/pack> gundam` (1,651 pages) and
  `bench/run.sh omnidocbench-v1.0 deepseek <org/pack> <gundam|base>` (981 pages), resumable as
  in stage 1, with each model's published evaluation settings (prompt, repetition guard,
  generation cap).
- Run `python3 bench/score.py omnidocbench <run dir>` and get
  `bench/results/omnidocbench-v1.5.<model>.<pack>.<mode>.json` and `…-v1.6…` (and
  `omnidocbench-v1.0…` for the v1.0 runs): the toolkit's scores, read exactly as the toolkit's
  own result tables read them, with nothing from the dataset.
- Read in `docs/benchmarks.md` two comparison tables beside the authors' numbers:
  Unlimited-OCR against its paper's Table 1 (v1.5 and v1.6: text edit distance, table TEDS,
  table TEDS-S, reading-order edit distance), and DeepSeek-OCR against its paper's Table 3
  (v1.0, English and Chinese edit distances: overall, text, formula, table, order; `gundam`
  beside the Gundam row, `base` beside the Small row). Plus a cost-of-compression table for the
  smaller packs, and a plain statement of what is not compared (the formula CDM score and
  therefore Unlimited's Overall).

Checks: `python3 -m unittest discover -s bench/tests -t .` passes; `swift test` passes; the
`--authors-eval` CLI checks below pass; `bench/results/omnidocbench-*.json` exist for every
row of the new tables; `scripts/gate.sh` still passes byte-identical (the CLI without the new
flag is unchanged).

## 2. Fences

- No change to the mlx-swift-lm fork or PR 473; the pin stays `a07b5fe`. The repetition guard
  uses the engine's existing `SlidingWindowNoRepeatNGramProcessor`.
- No Python model is run. Python fetches data, installs the scorer and scores text files; the
  OmniDocBench toolkit loads no model (its dependencies have no torch or transformers, and its
  BLEU/METEOR modules, which would download, are not configured). Scoring runs with
  `HF_HUB_OFFLINE=1`.
- No dataset content is committed: no OmniDocBench pages, ground truth, page file names or
  model output on them. OmniDocBench's data is "for research purposes only and not for
  commercial use"; the toolkit is Apache-2.0 and is downloaded, not vendored. Committed:
  scripts, pins (revision ids and sha256s), aggregate scores. Test samples are synthetic.
- Only the model authors' own published numbers are quoted (Unlimited-OCR paper Table 1,
  DeepSeek-OCR paper Table 3). No other model's row, and not OmniDocBench's own leaderboard
  row for Unlimited-OCR (94.00): it is the benchmark team's run, not the authors'.
- No formula CDM score and no Overall in this stage (Approach, "Formulas").
- No new reading modes. Unlimited's authors define `base` for a single page as one 1024² view;
  the port's single-page `base` is 640² (DeepSeek's Small), so Unlimited `base` is not run.
  DeepSeek's Tiny, 1024 Base, Large and Gundam-M rows have no Swift counterpart.
- `scripts/gate.sh`, `scripts/gate-book.sh`, `Fixtures/` and stage 1's Fox and Alice code
  paths and results do not change. The benchmarks stay out of every merge lane.
- Tracked files name no path on this Mac (CLAUDE.md, "Published").

## 3. Approach

**Versions and page sets.** OmniDocBench lives on Hugging Face as `opendatalab/OmniDocBench`
(branches `main` = v1.6, `v1_5`, `v1_0`) and its toolkit on GitHub as
`opendatalab/OmniDocBench` (branches `main`, `v1_5`, `v1_0`). Measured 2026-12-10:

| Version | Pages | Hub revision | Toolkit commit | Used for |
|---|---|---|---|---|
| v1.6 | 1,651 (1.45 GB of PNG) | `aa1ee96` | `main` `ae0617a` | Unlimited-OCR, Table 1 lower block |
| v1.5 | 1,355 | `91fe284` | `v1_5` `59b103c` | Unlimited-OCR, Table 1 upper block |
| v1.0 | 981 (0.41 GB) | `f5f559b` | `v1_0` `337cc26` | DeepSeek-OCR, Table 3 |

The 1,355 v1.5 pages are 1,355 of the v1.6 pages with byte-identical images (Hub LFS sha256
equal for all 1,355; v1.6 marks them `subset: v1.5` and adds 296 `*_hard` pages), so one
1,651-page run is scored against both. v1.0 shares 754 images byte-for-byte with v1.6; the
other 227 (newspapers and notes, re-rendered at 200 DPI in v1.5) differ, so v1.0 is its own
981-page image set and its own runs. The toolkit's `src/` on `main` has not changed since
2026-04-10 (`ab619d6`), before Unlimited-OCR's paper (2026-06-23), so the pinned `main` scores
with the code that was current when the authors reported.

**Which version DeepSeek-OCR used** (our reading). Table 3 names no version. Its other rows
are copied from OmniDocBench's leaderboard, and they match the v1.0 leaderboard exactly
(Marker-1.7.1 0.296/0.497, Mathpix 0.191/0.364, MinerU2.0 0.133/0.238, GOT-OCR 0.287/0.411,
English/Chinese overall); v1.5 dropped the English/Chinese split. So DeepSeek is scored on
v1.0. The docs say this is inferred.

**What is compared with what.**

| Ours | Published | Comparable? |
|---|---|---|
| Unlimited `gundam`, prompt `document parsing.`, v1.5 and v1.6 | Unlimited-OCR paper (arXiv 2606.23050) Table 1: v1.5 TextEdit 0.038, TableTEDS 90.93, TEDS-S 94.07, ReadOrder 0.045; v1.6 0.042, 90.16, 93.32, 0.129 | Four of six columns. FormulaCDM (92.61 / 95.79) and Overall (93.23 / 93.92) are not scored here. A comparison with the published scores under the settings stated here: the paper does not state its mode (it names Base only for a throughput figure); `gundam` is the model card's single-image example. Parity with the authors' run is unverified, and the docs say so |
| DeepSeek `gundam`, prompt `<|grounding|>Convert the document to markdown.`, v1.0 | DeepSeek-OCR paper (arXiv 2510.18234) Table 3, Gundam row: En 0.127 / 0.043 / 0.269 / 0.134 / 0.062, Zh 0.181 / 0.097 / 0.432 / 0.089 / 0.103 | Yes, under the settings stated here: all ten numbers are edit distances the toolkit computes without CDM. The paper reports 795 vision tokens a page for Gundam but not its tile cap; the cap of 6 comes from the authors' released evaluation config, so parity with the paper's run is likely but unverified, and the docs say so |
| DeepSeek `base` (one 640² view, 100 tokens), same prompt, v1.0 | Table 3, Small row: En 0.221 / 0.142 / 0.373 / 0.242 / 0.125, Zh 0.284 / 0.24 / 0.53 / 0.159 / 0.205 | Yes, as for Fox in stage 1 |
| Formula edit distance (Unlimited), groupings by document type and language, 8-bit and app packs | none | New numbers, labelled so |

**Each model's published evaluation settings** (rule in OCRCore, on `OCRModelKind`; the CLI
only selects it). A new CLI flag `--authors-eval` applies, per model, what its authors' own
evaluation code uses, and nothing else changes without it:
- DeepSeek-OCR: from `DeepSeek-OCR-vllm/config.py` and `run_dpsk_ocr_eval_batch.py` (the
  authors' OmniDocBench batch script): prompt `<|grounding|>Convert the document to
  markdown.`, a no-repeat n-gram guard of 40 tokens over a 90-token window with `<td>` and
  `</td>` exempt (their ids looked up in the pack's tokenizer, not hard-coded), a total
  sequence length of 8192 (vLLM `max_model_len=8192`, which bounds prompt plus output; its
  `max_tokens=8192` never binds first), and a Gundam tile cap of 6 (`MAX_CROPS = 6` in the
  released `config.py`, the file that script imports; the paper allows 2–9 and the port's
  default is 9). The tile cap uses the engine's existing `maxNumTilesContextKey`.
- Unlimited-OCR: from its model card and `modeling_unlimitedocr.py`: prompt
  `document parsing.` (its registered default), guard 35 over 128
  (`SlidingWindowNoRepeatNGramProcessor.unlimitedOCRSingleImage()`), and a total sequence
  length of 32768 (`infer(max_length=32768)`, passed to Hugging Face `generate`, where it
  bounds prompt plus output). Tile cap: the pack's own 32, which the model card does not
  change.
- The total length is a total, not an output cap. Swift's `maxTokens` counts generated tokens
  only, so OCRCore enforces it in the logit-processor chain it already builds for the guard
  (`LogitProcessor.prompt(_:)` receives the prompt tokens, image tokens included): once prompt
  plus generated tokens reach the limit, the next token is forced to end-of-sequence, which
  ends the stream and is not text, so exactly limit − prompt tokens of text are generated, as
  the references produce. Under `--authors-eval` the per-page `maxTokens` is set to the
  model's total length (never binding before the stop; today's 8192 default would cut
  Unlimited short), and `--max-tokens` with `--authors-eval` is refused. Unit-tested on the
  arithmetic; the docs name it.
Why it is needed (measured): on 20 sample pages without a guard, DeepSeek looped on 1 page
(one line 598 times, to the 8192 cap) and Unlimited on 2 (373 and 451 repeats). Both authors'
scripts run with the guard, so a run without it scores a different decoder.
`--authors-eval` sets the prompt only when `--prompt` is not given; `run.sh` passes it for the
OmniDocBench benchmarks and not for Fox or Alice. The CLI prints the resolved settings on
stderr, as it prints the prompt today.

**Resuming safely** (`bench/runmeta.py`, which owns the comparison). `run.json` records the
resolved settings (prompt, guard size and window, exempt token ids, total length, tile cap)
and `runmeta.same_run_inputs` compares them, so a resumed run cannot mix decoders; a
mismatch refuses, and the old run is moved aside by hand, as in stage 1. The engine commit is
compared too for the OmniDocBench benchmarks (stage 1's known gap, closed for these), and
`run.sh` refuses to start or resume an OmniDocBench run from a checkout with uncommitted
changes under `Sources/` or in `Package.swift`/`Package.resolved`, since it records `HEAD`
but builds the working tree.

**Post-processing before scoring** (`bench/score.py`, one rule per model, each copied from
the authors' own code and cited):
- DeepSeek: `run_dpsk_ocr_eval_batch.py`'s `clean_formula` (drop `\quad (…)` inside
  `\[…\]`) and its removal of `<|ref|>…<|/ref|><|det|>…<|/det|>` pairs and `<center>` tags,
  with its blank-line folding.
- Unlimited: the model card's `remove_det` ("For OmniDocBench evaluation, you need to perform
  the following post-processing"): drop `<|det|>label [box]<|/det|>` markers, drop `image`
  blocks, join a block's lines with one newline and blocks with a blank line.
Stage 1's `strip_model_markup` is not reused: these are different, published rules.

**Scoring** (`bench/score.py` owns every rule; the toolkit is a pinned dependency it drives).
`score.py` writes the post-processed pages to `<run dir>/pred-<version>/<image stem>.md`,
writes a toolkit config (end-to-end, `quick_match`, metrics: text Edit_dist; formula
Edit_dist; table Edit_dist, plus TEDS for v1.5/v1.6 only (v1.0's comparison is four edit
distances); reading-order Edit_dist; no CDM; each version's own default timeouts; workers =
half the cores where the version's config takes a worker count, which only `main` (v1.6)
does: v1.0 and v1.5 match pages one at a time with no page timeout), runs that version's `pdf_validation.py` in its
environment with the run's ground truth, and reads the toolkit's `metric_result.json` the way
the toolkit's own result tables read it:
- v1.5/v1.6 (`tools/generate_result_tables.ipynb` on `v1_5`, `skills/scripts/parse_results.py`
  on `main`): text, formula, table and order edit distance = `[category]["all"]["Edit_dist"]
  ["ALL_page_avg"]`; TEDS and TEDS-S = `["table"]["page"][…]["ALL"] × 100`.
- v1.0 (`tools/generate_result_tables.ipynb` on `v1_0`): each edit distance =
  `[category]["page"]["Edit_dist"]["language: english" | "language: simplified_chinese"]`;
  overall = the mean of text, formula, table and order (checked: it reproduces GOT-OCR's
  0.287 and MinerU2.0's 0.133 from their components).
Page sets: a version is scored when the run holds an output for every page of that version's
ground truth; pages the run has beyond it are left out (the 1,651-page run scored as v1.5 uses
its 1,355). A run missing a ground-truth page is refused, and so is a run whose recorded
image sha256 for a ground-truth page differs from that version's image (the 227 pages whose
v1.0 and v1.6 images differ make this a real case); `fetch.py` keeps each version's local
image manifest for this check. A run that `run.sh` made with
`--sample <n>` (the first n pages of the set, for the smoke test) is scored against the ground
truth cut to its own pages, and its results file is named `…sample…` and not committed.

The results JSON is built from an allowlist, never by copying `run.json`: benchmark, version,
model, pack, pack revision, mode, resolved settings, engine and ocrduet commits, toolkit
commit, ground-truth revision and sha256, one sha256 over the run's sorted image manifest,
page count, the timeout fallback counts the toolkit reports (a page whose matching times out
is scored by a fallback, which can depend on machine speed), the scores, and per-group
aggregates (document type, language). No page file name and no per-page row. (Stage 1's
results copy `run.json`, which for Fox carries its generic image names; that is left as is.)
Toolkit output goes to a fresh folder per scoring under the run, not into the toolkit's own
`result/`.

**Formulas.** The toolkit's formula score, CDM, renders both formulas with LaTeX and compares
the images. It needs Linux, TeX Live 2025 with CJK fonts, ImageMagick 7 and Ghostscript; the
toolkit's reference environment is a Docker image of 13.65 GB compressed, built for amd64
only (it would run under Rosetta through `linux-run --amd64`), and none of TeX Live,
ImageMagick or Docker is installed here. Measured: this Mac's container store already holds
107 GB on the internal drive, which has 199 GB free against its 150 GB floor. So this stage
reports formula edit distance (a new number) and not CDM, and therefore not Unlimited's
Overall; the docs say why. CDM becomes the stage-3 line of the Roadmap in `STATE.md` ("needs
a CDM environment: the toolkit's image with the container store moved to the external SSD,
or a native TeX Live and ImageMagick 7; then Unlimited's FormulaCDM and Overall can be set
beside its paper").

**Fetching** (`bench/fetch.py` owns every download and check). `fetch.py omnidocbench`
downloads, from the pinned Hub revisions, `OmniDocBench.json` for each version and every
image of the v1.6 and v1.0 sets. `bench/omnidocbench.json` is a short committed pin file:
the three Hub revisions, the sha256 and page count of each version's `OmniDocBench.json`, the
three toolkit commits and the sha256 of each toolkit tarball. A Hub revision is a git commit,
so it fixes every image's bytes; `fetch.py` checks each image against the sha256 the Hub's
tree listing reports for that revision (its LFS id) and refuses a mismatch. No page file name
is committed. It downloads each
toolkit as a GitHub source tarball at its commit (sha256 pinned) and installs it into
`$OCRDUET_BENCH_DIR/omnidocbench/toolkit/<version>/venv` with `python3.10 -m venv` and
`pip install` of that version's exact pins (`requirements.txt` on `v1_0`/`v1_5`, the
`pyproject.toml` pins on `main`). Python 3.10 (the version every toolkit branch was pinned
for, and the one measured here) is a stated requirement in the docs.
The pin file is written by hand once (it holds eleven values); there is no command to
regenerate it, since moving to a new OmniDocBench revision means new published numbers to
compare with and a new plan. Downloads are plain HTTPS `resolve/<revision>/` URLs, as Fox's fetch uses, so the Hub
CLI is not involved. Disk: about 1.9 GB of pages and ground truth, about 2 GB of
environments (measured: 816 MB each for v1.0 and v1.5, 401 MB for v1.6).

**Running** (`bench/run.sh` owns only the matrix). Two new benchmark names, each a directory
of symlinked page images in a stable order: `omnidocbench` (the 1,651 v1.6 images) and
`omnidocbench-v1.0` (the 981 v1.0 images). Each calls `ocrduet … --authors-eval --out-dir`.
`run.json` records the flag. Each model runs only where its authors published: Unlimited on
`omnidocbench` (scored as v1.5 and v1.6), DeepSeek on `omnidocbench-v1.0`. DeepSeek on v1.6
would be 11 more hours of generation with no published number beside it, so it is not run.
The matrix, six packs as in stage 1, timed on the 20 sample pages with the machine to itself
(2026-12-10, 20:12–20:36, without the guard, so the looping pages ran to the cap):

| Runs | Pages each | Seconds a page | Generation |
|---|---|---|---|
| Unlimited `gundam`: bf16, 8-bit, 6-bit | 1,651 | 8.5, 6.4, 7.2 | 10.1 h |
| DeepSeek `gundam`: bf16, 8-bit, 4-bit | 981 | 8.9, 8.4, 7.4 | 6.7 h |
| DeepSeek `base`: bf16, 8-bit, 4-bit | 981 | 12.6, at most 21.3 (timed while another job shared the GPU), 7.5 | at most 11.3 h |
| Total | | | at most 28 h |

Scoring (v1.6 toolkit, 8 workers, alone): 112 s for the 20 pages, 5.6 s a page. Unlimited's
three runs are scored twice (v1.6, 1,651 pages; v1.5, 1,355) and DeepSeek's six once (v1.0,
981): 14,904 page scorings, at most about 23 h. The v1.0 toolkit scored its demo in a third
of v1.6's time, and the guard removes the looping pages that are slowest to match, so both
figures are meant as upper bounds, but v1.0 and v1.5 scoring was timed only on the toolkit's
18 demo pages, not on model output. So about 51 hours, one run after the other, is an
estimate, not a ceiling. Each pack is scored and its results file written as soon as its run
ends, so a slow or stalled scoring never holds back finished packs. The matrix is
unattended and resumable. Scoring a finished pack while the next one
generates may shorten that; it was not measured with the machine to itself, so the plan does
not count on it.

**Who writes the code** (our reading of John's stage-1 instruction, 2026-12-10: "make sure
to use codex to do coding work"). Codex writes the code and tests of steps 1–4, as
`codex-rescue` helpers the build session starts, each told the files it may change; the build
session reviews each result, runs the checks, and does the runs, docs and close-out itself.

**Dependencies point one way:** `run.sh` → `ocrduet` → OCRCore → the engine; `score.py` →
the toolkit (a subprocess in its own environment) and reads run folders and fetched data;
nothing in Swift reads `bench/`.

Measured in planning, 2026-12-10 (scratch copies under the scratchpad and
`~/.cache/ocr-duet/bench/omnidocbench-probe`, CLI built at `efe82b7`, pin `a07b5fe`):
- Page sets and byte identity across versions, the toolkit pins, and the v1.0 match of Table
  3's other rows: as above.
- All three toolkit versions install on this Mac (Homebrew Python 3.10, exact pins) and run
  their demo set without CDM: exit 0, v1.0 47 s, v1.5 25 s, v1.6 153 s for 18 pages. A second
  run of v1.5 and of v1.6 gave identical `metric_result.json`.
- End to end on 20 sample pages (two per document type, fixed seed): post-processing as
  above, then the v1.6 toolkit: DeepSeek 4-bit `gundam` text edit 0.183, TEDS 72.7, order
  0.267; Unlimited 6-bit `gundam` text 0.091, TEDS 78.3, order 0.183. A smoke test on 20
  pages without the guard, not results.
- Run times: the matrix table above. Timings taken while another benchmark shared the GPU
  read up to 3× slower; only DeepSeek 8-bit `base` is such a timing, used as an upper bound.

Open guesses: None

Steps:
1. `bench/omnidocbench.json` pin file and `fetch.py omnidocbench`:
   ground truth and images at the pinned revisions, sha256 checked against the pin and the
   revision's tree listing, toolkits downloaded and installed; unit tests on synthetic pins,
   listings and archives (safe extraction, refusing a wrong checksum).
2. OCRCore: each model's published evaluation settings and the repetition guard on the
   per-page path, with the total-length limit; `ocrduet --authors-eval`; `runmeta.py`
   comparing the resolved settings; unit tests for the settings, the token-id lookup, the
   length arithmetic and the run comparison; the CLI checks below.
3. `score.py`: the two post-processing rules (unit-tested on synthetic outputs, including the
   model card's and the batch script's own examples) and prediction folders.
4. `score.py`: toolkit config, the run, reading `metric_result.json` per version as above,
   results JSON; unit tests with a synthetic `metric_result.json` and a fake toolkit.
5. `run.sh`: the two benchmark names and `--sample <n>`; a 5-page sample run of each model
   scored end to end.
6. Run the matrix and score each pack as it finishes (unattended, about 51 hours estimated).
7. `docs/benchmarks.md`, README "How accurate it is", STATE.md (Now, Roadmap stage 3 for CDM,
   Known gaps), CLAUDE.md's benchmark line: the method, the tables beside the authors'
   numbers, what is not compared and why, credits.

## 4. Machinery

- `ocrduet --authors-eval`: selects each model's published evaluation settings (prompt,
  repetition guard, total sequence length, DeepSeek's tile cap). Needed to compare with the
  authors at all; off by default so the app, the gate and stage 1 are unchanged.
- The total-length stop inside the logit-processor chain: the references bound prompt plus
  output, and Swift's `maxTokens` bounds output only.
- `bench/run.sh … --sample <n>`: a run of the first n pages of a set, scored against cut ground
  truth and never committed; it is how the build proves the pipeline before a day of
  generation.
- Three pinned Python environments for the scorer under `$OCRDUET_BENCH_DIR`, built by
  `fetch.py`: the toolkit's versions need different pins (v1.0/v1.5 a 140-package
  `requirements.txt`, v1.6 its own `pyproject.toml`).

## 5. Tests

- unit: `fetch.py` refuses a ground-truth file or image whose sha256 differs from the pin, a
  toolkit tarball with an unsafe member, and a bench folder inside a repository.
- unit: the DeepSeek and Unlimited post-processing rules on synthetic outputs reproduce what
  the authors' code produces (cases copied from the batch script's regexes and the model
  card's function).
- unit: reading a synthetic `metric_result.json` per version gives the published table's
  columns (v1.0 English/Chinese and the four-way mean; v1.5/v1.6 page averages and × 100).
- unit: `score.py` scores a version from a run that covers its ground truth (a 1,651-page run
  as v1.5), refuses a run missing a ground-truth page, cuts the ground truth for a `--sample`
  run, records timeout fallbacks, and writes no page file name (results built from the
  allowlist).
- unit: `runmeta.same_run_inputs` refuses a resume whose resolved settings or engine commit
  differ.
- unit: (Swift, `Tests/OCRCoreTests`) `OCRModelKind`'s published evaluation settings per
  model, the `<td>`/`</td>` id lookup failing loudly when the tokenizer lacks them, and the
  total-length stop (end-of-sequence forced exactly when prompt plus output reach the limit).
- CLI: the benchmark's own invocation (`run.sh … --sample 5`, through `--out-dir`) prints the
  resolved settings on stderr and records them in `run.json`, for both models.
- CLI: the guard is connected. On the planning sample's DeepSeek looping page (local data,
  not committed: one short line repeated 598 times without a guard), the output with
  `--authors-eval` differs from the output without it. Run in step 5. The guard's own
  semantics are the engine's and its tests'.
- CLI: `scripts/gate.sh` still passes (the default path is untouched).
- UI: none.

## 6. Size

Read first: stage 1 estimated 1,650 lines and was 1,761 without its generated files (107%).

- `bench/fetch.py` (OmniDocBench fetch, pin, toolkit install): 180
- `bench/score.py` (post-processing, toolkit driver, readers): 260
- `bench/run.sh` (two sets, `--sample`, clean-checkout check): 60
- `bench/runmeta.py`: 25
- `Sources/OCRCore`, `Sources/ocrduet` (`--authors-eval`, total-length stop): 130
- Tests (`bench/tests`, `Tests/OCRCoreTests`): 380
- Docs (`docs/benchmarks.md`, README, STATE.md, CLAUDE.md, model-notes): 180

Estimate: 1,215 lines added, not counting the generated `bench/omnidocbench.json` (about
30 lines) and `bench/results/omnidocbench-*.json`.

## 7. Documents

- `bench/fetch.py`: change — OmniDocBench fetch, image manifests, toolkit install
- `bench/omnidocbench.json` (new): change — pins: revisions, toolkit commits, sha256s
- `bench/run.sh`: change — two benchmark names, `--authors-eval`, `--sample`
- `bench/runmeta.py`: change — resolved settings and engine commit compared on resume
- `bench/tests/test_runmeta.py`: change — the resume comparison
- `bench/score.py`: change — post-processing, toolkit driver, readers
- `bench/tests/test_fetch.py`: change — OmniDocBench fetch rules
- `bench/tests/test_score.py`: change — post-processing and readers
- `Sources/OCRCore/OCRCore.swift`: change — published evaluation settings, guard on per-page
- `Sources/ocrduet/OCRDuetCommand.swift`: change — `--authors-eval`
- `Tests/OCRCoreTests/OCRCoreTests.swift`: change — settings tests
- `docs/benchmarks.md`: change — OmniDocBench method, tables, credits; "OmniDocBench … is a
  later stage" replaced
- `README.md`: change — "How accurate it is" (three test sets, the new rows); the prompt
  paragraph and table note `--authors-eval`; license paragraph names OmniDocBench
- `STATE.md`: change — Now line, Roadmap (stage 2 removed, stage 3 CDM added), Known gaps
- `CLAUDE.md`: change — the benchmark line names OmniDocBench and its non-commercial data;
  the prompt rule names the `--authors-eval` exception
- `docs/model-notes.md`: change — the per-page repetition guard under `--authors-eval`

Words that must no longer appear: `OmniDocBench, where Unlimited-OCR's own scores are published, is a later stage`
