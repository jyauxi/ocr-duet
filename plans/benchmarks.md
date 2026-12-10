---
status: approved
---

# Plan — accuracy benchmarks: Fox and the scanned Alice, against published scores

## 1. Outcome

A reader of ocr-duet learns three things from the README, in this order: how to run
DeepSeek-OCR and Unlimited-OCR on a Mac in Swift through MLX (with a plain note that it runs on
PR 473, a pending change, until that merges); how accurate the port is, beside the scores the
model authors published; and what the smaller 4/6/8-bit packs cost in accuracy against the
full-size (bf16) weights. The existing exact-match gate moves to a "how we check" section.

Afterwards the owner can:

- Run `bench/fetch.py fox` and `bench/fetch.py alice-scan` on a clean clone and get the Fox
  benchmark (from its Hugging Face home, checked against a committed sha256) and the Wikisource
  1866 Alice scan (page images, and validated page texts at pinned revision ids).
- Run `bench/run.sh <benchmark> <model> <pack> <mode>` and get one output file per page,
  resuming where it stopped.
- Run `bench/score.py <benchmark> <run dir>` and get the scores as a small JSON file.
- Read `docs/benchmarks.md`: the method, every command, and the results tables, including
  DeepSeek-OCR Small mode on Fox beside the paper's Table 2 numbers, and a cost-of-compression
  table for both models.
- Read in the README what each of the two Alice tests is for: the existing long-document test
  (92 generated pages, read in one fused run: stamina and "nothing changed"), and the new
  scanned-book test (a real 1866 printing: accuracy on real paper).

Checks: `python3 -m unittest discover -s bench/tests -t .` passes; `swift test` passes; the
`--out-dir` and token-count CLI checks below pass; `bench/results/*.json` exist for every row
of the results tables; `scripts/gate.sh` and `scripts/gate-book.sh` still pass byte-identical.

## 2. Fences

- No change to the mlx-swift-lm fork or PR 473. The pin stays `4de96de`.
- No Python model is run, ever. Python only fetches data and scores text files.
- No dataset content is committed: no Fox images, ground truth or model output on Fox pages
  (Fox is CC BY-NC-SA 4.0), and no Alice scan pages, texts or outputs either. What is committed
  is scripts, checksums and revision ids, scores and instructions. Test samples are synthetic.
- No ranking against other OCR models. The only published numbers quoted are the authors' own
  for these two models.
- No new reading modes in the port. It has `gundam` and `base` (base = 640 px for a single
  DeepSeek page, the paper's "Small"); the paper's Tiny, 1024 Base and Large rows have no Swift
  counterpart, are not reproduced, and the docs say so.
- `scripts/gate.sh`, `scripts/gate-book.sh`, `Fixtures/` and their expected files do not change,
  and the CLI's stdout without `--out-dir` stays byte-identical. The benchmarks are not a merge
  lane: they take hours and are run by hand.
- Tracked files name no path on this Mac (CLAUDE.md, "Published").
- OmniDocBench is not in this plan (see Approach, "Stages").

## 3. Approach

**Stages.** This plan is stage 1: the benchmark machinery, Fox, the Alice scan and the README
message. Stage 2, a later plan, adds OmniDocBench (v1.6, 1,651 pages, 1.55 GB), where
Unlimited-OCR's published scores (93.23 on v1.5, 93.92 on v1.6) and DeepSeek-OCR's Gundam rows
can be compared. It is split off because its scoring needs the OmniDocBench toolkit (the formula
score needs TeX Live and ImageMagick 7, or the project's Docker image), DeepSeek's Table 3 does
not name its OmniDocBench version, and 1,651 pages per model and pack is days of generation.
STATE.md's Next gets a one-line Roadmap entry for it.

**What is compared with what.**

| Benchmark | Ours | Published | Comparable? |
|---|---|---|---|
| Fox, English pages, 600–1300 ground-truth tokens | DeepSeek `--mode base` (640 px, 100 vision tokens), prompt `Free OCR.` | DeepSeek-OCR paper Table 2, Small row, per token bucket | Yes: same mode, prompt and subset rule |
| Fox, same pages | DeepSeek `gundam`; Unlimited `gundam` and `base` | none | New numbers, labelled so |
| Alice scan, 183 body pages | DeepSeek and Unlimited, `gundam`, per page, all six packs | none | New numbers |
| Cost of compression | the same runs at bf16, 8-bit and the gate's packs | none | New numbers |

Packs: `mlx-community/DeepSeek-OCR-bf16` (6.68 GB), `mlx-community/DeepSeek-OCR-8bit`
(3.93 GB), `mlx-community/DeepSeek-OCR-4bit` (the gate's, already cached);
`mlx-community/Unlimited-OCR-bf16` (6.68 GB), `mlx-community/Unlimited-OCR-8bit` (3.93 GB),
`mlx-community/Unlimited-OCR-6bit` (the gate's, already cached). All MIT, fetched into the
Hugging Face cache. Every pack runs every row; at about 3 seconds a page the whole matrix is
about four hours (Approach, measured).

**Per-page output** (rule in OCRCore, `Sources/OCRCore/OCRCore.swift`; the CLI only writes).
`OCRPipeline.transcribe` today yields one flat stream with `----- page N -----` separators, so
OCRCore gains a per-page form that reports which page each chunk belongs to and when a page
ends, and the page-output rule: `<out dir>/<page image stem>.md`, written to a temporary file
and renamed into place when the page ends, so a killed run never leaves a half file that counts
as done; a page whose file exists is skipped and logged as `[ocrduet] skip <stem>` on stderr.
`ocrduet --out-dir <dir>` uses it; stdout still streams with separators, which page files never
contain. The model is loaded once per run. `run.json` (written by `run.sh`) takes the pack id
from its arguments, because the CLI's display names hard-code the 4-bit and 6-bit packs.

**Token counts** (rule in OCRCore, next to `TransformersTokenizerLoader`). Fox's subset and
buckets are counted in DeepSeek-OCR tokenizer tokens. `ocrduet --count-tokens <file>...`
loads only the tokenizer (not the model), encodes each file's text with the tokenizer's
special tokens (its start marker) and without the chat template, and prints `<count>\t<file>`
per line. It is separate from the
existing `--text-file` probe, which loads the whole model and applies the chat template.
`bench/run.sh fox-counts` writes the counts to the Fox data folder once; `score.py` reads them.
Counting with the start marker reproduces the paper's buckets exactly (measured below); the
docs say so, since the paper does not state its rule.

**Scoring** (`bench/score.py` owns every scoring rule; two rule sets, kept apart).
- Fox: a standard-library copy of Fox's official script (`ucaslcl/Fox`,
  `eval_tools/eval_ocr_test.py`), English pages only. Its tokenisation is copied exactly
  (the same split call). Two numbers per page, averaged: "precision" as that script reports it,
  which because of its swapped arguments is the share of distinct ground-truth words found in
  the output (recall; the docs say so and report it under the paper's name); and character edit
  distance divided by the longer string's length. No normalisation, as in the script. The paper
  never defines its precision; the docs say we use Fox's own script, as the independent re-test
  (arXiv 2601.03714) did. Per token bucket and overall for the 600–1300 subset, plus all pages.
- Model markup: Unlimited's default prompt returns grounded layout (`<|ref|>…<|/ref|>` labels
  and `<|det|>…<|/det|>` boxes), and some modes emit `<center>` tags. `score.py` removes these
  before either rule set, the way DeepSeek-OCR's own evaluation script cleans its output; the
  prompts stay each model's registered default.
- Alice: one normalisation on both sides — whitespace collapsed, line-end hyphens joined,
  typographic quotes and dashes folded to ASCII. Wikitext reduced to text: `<noinclude>` parts
  split off as the page's header and footer; `{{sc|…}}`, `{{c|…}}`, `{{larger|…}}`,
  `{{asc|…}}`, `{{hws|…}}`/`{{hwe|…}}` (words split across pages: each page keeps the half it
  printed) and `[[File:…]]` handled; any other template is reduced to its last argument and
  counted in the report. The model's first and last lines are dropped when they match the
  page's header or footer closely (a similarity threshold the builder sets and tests), since
  the model's reading of a page number may itself be wrong. Reported: word recall and edit
  distance, per page and overall.

**Alice scan source** (`bench/fetch.py` owns fetching and checks). Measured 2026-12-10: the
file has 228 pages; Wikisource marks 201 validated (level 4) and 27 "without text" (level 0:
blanks and plates); 183 pages carry body text (25,809 words); on 184 pages the printed header,
page number or signature mark sits in the `<noinclude>` part. Page images come from Wikimedia's
page renderer at 1920 px wide (about 550 KB a page, about 125 MB; the source is 2357 px). A
rendered page is not guaranteed byte-stable over time, so the fixed points are the source
file's sha1 as Commons reports it (fetch refuses a different scan) and each text's revision id;
each page image's sha256 is recorded in `run.json`, not enforced. Requests carry a generic
client name. Credit: scan public domain; texts CC BY-SA 4.0, Wikisource contributors, with the
index page link, in the README and the docs.

**Running** (`bench/run.sh` owns only the matrix). It builds a directory of the benchmark's
page images (symlinks, stable order), then calls `ocrduet <dir> --model <m> --model-path <pack>
--mode <mode> --out-dir <run dir>`. Data and run folders live under `$OCRDUET_BENCH_DIR`
(default `~/.cache/ocr-duet/bench`), never in the repository.

**Results** go to `bench/results/<benchmark>.<model>.<pack>.<mode>.json` (scores only, plus
the `run.json` fields). `docs/benchmarks.md` holds the tables and every command; the README
gets a short summary and links there.

**Who writes the code** (John, 2026-12-10: "make sure to use codex to do coding work").
Codex writes the code and tests of steps 1–5 and 9, as `codex-rescue` helpers the build session
starts, each told the files it may change; the build session reviews each result, runs the
checks, and does the benchmark runs, docs and close-out itself. A Codex result that fails review
goes back to Codex once with the findings before the build session fixes it.

**Dependencies point one way:** `run.sh` → `ocrduet` → OCRCore; `score.py` reads run folders,
counts and fetched data; nothing in Swift reads `bench/`.

Measured in planning, 2026-12-10 (scratch runs, CLI built at the pin `4de96de`):
1. The port loads `mlx-community/DeepSeek-OCR-bf16` and `mlx-community/Unlimited-OCR-bf16`
   by `--model-path` and reads Fox pages sensibly: on three 800–900-token pages (`en_3`,
   `en_10`, `en_17`) the distinct-word recall is 0.85–0.98 for every model, pack and mode,
   bf16 and the gate's packs within about 0.01 of each other. The CLI's log still names the
   4-bit and 6-bit packs when loading bf16 (display names are hard-coded), as Approach says.
2. Speed: three pages took 9–14 s per run including the model load (0.4–1.7 s), so about 3 s a
   page for both models, both modes and both sizes. Fox (112 pages × 12 runs) is about 70
   minutes, the Alice scan (183 pages × 6 runs) about an hour; with 8-bit, under four hours.
3. Fox's zip (sha256 `597cd961e2a6ebb85a6356ca522b01992c9c0cf81d2281133baa6eb5db48b8c6`)
   holds `focus_benchmark_test/en_page_ocr.json` with 112 entries over
   `focus_benchmark_test/en_pdf_png/` (112 images); its own prompt is `OCR this image:`.
   Counted with DeepSeek-OCR's tokenizer including its start marker, exactly 100 pages fall in
   600–1300 tokens, in buckets 7, 28, 28, 14, 11, 8, 4: the paper's Table 2 page counts
   exactly. Without the start marker the buckets come out 8, 28, 27, 14, 12, 7, 4.

Open guesses: None

Steps:
1. OCRCore per-page form and page-output rule (temp file, rename, skip), with unit tests;
   `ocrduet --out-dir`; CLI check on a two-image directory.
2. OCRCore tokenizer-only count and `ocrduet --count-tokens`; CLI check on a fixed text.
3. `bench/fetch.py` (fox, alice-scan): Fox sha256, Commons sha1, pinned revision ids in
   `bench/alice-scan.json`; unit tests on synthetic samples.
4. `bench/score.py`: Fox rules, markup removal, wikitext reduction, header and footer match,
   Alice normalisation, buckets; unit tests with hand-worked examples.
5. `bench/run.sh` (runs, `fox-counts`, `run.json`); one Fox page end to end through fetch,
   run and score.
6. Run Fox for the matrix in Approach; score; commit the results.
7. Run the Alice scan for the matrix in Approach; score; commit the results.
8. `docs/benchmarks.md`; README rewritten to the Outcome's message, both Alice tests explained,
   results summary, the crop-mode row corrected; `docs/model-notes.md` states base's sizes;
   CLAUDE.md Verify and STATE.md updated, with the OmniDocBench Roadmap line.
9. `merge-gate.toml`: `bench/*.py`, `bench/run.sh` and `bench/tests/` map to the `scripts`
   lane, whose command also runs `bench/tests`; `bench/results/` and `bench/*.json` go in
   `ignore`; the header comment describes it.
10. Close out: gate and book gate byte-identical, review, merge with `scripts/merge.sh`.

## 4. Machinery

- Per-page form of `OCRPipeline.transcribe` (page boundaries reported): per-page files need
  them, and the flat stream cannot give them.
- `ocrduet --out-dir` resume (skip a page whose file exists; temp file then rename): runs take
  hours and an interrupted run must not start over or count a half page.
- `ocrduet --count-tokens` (tokenizer-only load): Fox's subset is defined in that tokenizer's
  tokens, and no Python tokenizer is wanted.
- `bench/run.sh fox-counts` and the counts file it writes: score.py buckets from it.
- `bench/fetch.py` checks: Fox zip sha256 and the Commons source sha1 must match, and texts are
  fetched by revision id, so a changed upstream file cannot silently change a score.
- `merge-gate.toml` mapping for `bench/` (step 9): the scoring rules must run their tests when
  they change, and results must not start the model lanes.

## 5. Tests

- unit: OCRCore page-output naming (image stem → `<stem>.md`), skip-existing, and that a page
  is visible only after its rename.
- unit: OCRCore page boundaries from the per-page form on a stubbed generator (no tensors).
- unit: `score.py` Fox precision (recall-as-precision) and edit distance on hand-worked
  strings, including the argument swap and the script's split on newlines and double spaces.
- unit: markup removal (`<|ref|>`, `<|det|>`, `<center>`).
- unit: wikitext reduction on synthetic samples covering each listed template, `<noinclude>`
  header and footer, and an unknown template.
- unit: header and footer match with an OCR error in the page number; normalisation (hyphen
  join, quotes, dashes, whitespace).
- unit: token buckets from counts (600–1300 in 100-token steps; edges).
- unit: `fetch.py` refuses a Fox zip or scan whose checksum does not match.
- CLI: `ocrduet <two-image dir> --model deepseek --out-dir <tmp>` writes two `.md` files
  without separators; a second run with one file present prints one `[ocrduet] skip` line and
  writes only the other.
- CLI: `ocrduet --count-tokens <fixed file>` prints the expected count.
- CLI: `scripts/gate.sh` 10 PASS and `scripts/gate-book.sh` PASS, byte-identical.
- UI: none.

## 6. Size

`git log --grep '^Size: '` in ocr-duet returns nothing, so there is no calibration.

- OCRCore per-page form, output rule, token count: ~150; CLI options ~50; Swift tests ~100.
- `bench/fetch.py` ~220; `bench/score.py` ~280; `bench/run.sh` ~90; `bench/tests/` ~320.
- `docs/benchmarks.md` ~220; README ~150 changed; CLAUDE.md, STATE.md, model-notes ~50;
  `merge-gate.toml` ~20.
- Generated, not counted: `bench/alice-scan.json`, `bench/results/*.json`.

Estimate: about 1,650 lines added. Large (new machinery, a merge-procedure change, over 300
lines).

## 7. Documents

- `README.md`: change — the three-part message, "pending change" note, both Alice tests under
  distinct names, results summary, Wikisource credit, crop-mode row, link to the docs.
- `docs/benchmarks.md` (new): change — method, commands, credits, results, what is not
  comparable and why.
- `docs/model-notes.md`: change — `base` mode's sizes (640 single page, 1024 multipage).
- `CLAUDE.md`: change — Verify names the benchmarks as hand-run, not a gate; `bench/` rules.
- `STATE.md`: change — Now, Done, and Next with the OmniDocBench Roadmap line.
- `merge-gate.toml`: change — the `bench/` mapping and header comment.
- `Sources/OCRCore/OCRCore.swift`: change — per-page form, page-output rule, token count.
- `Sources/ocrduet/OCRDuetCommand.swift`: change — `--out-dir` and `--count-tokens`.
- `Tests/OCRCoreTests/OCRCoreTests.swift`: change — the new OCRCore rules.
- `bench/fetch.py` (new): change
- `bench/score.py` (new): change
- `bench/run.sh` (new): change
- `bench/alice-scan.json` (new): change
- `bench/tests/test_fetch.py` (new): change
- `bench/tests/test_score.py` (new): change
- `bench/results/` (new): change — one JSON per scored run.

## 9. Permissions

- command Bash(hf download mlx-community/DeepSeek-OCR-bf16 *)
- command Bash(hf download mlx-community/Unlimited-OCR-bf16 *)
- command Bash(hf download mlx-community/DeepSeek-OCR-8bit *)
- command Bash(hf download mlx-community/Unlimited-OCR-8bit *)
- command Bash(python3 bench/fetch.py *)
- command Bash(bench/run.sh *)
