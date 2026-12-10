# Accuracy benchmarks

How accurate the Swift port of DeepSeek-OCR and Unlimited-OCR is, measured two ways:

- **Fox**, the English page benchmark the DeepSeek-OCR paper reports in its Table 2. One row
  of that table can be run here exactly as the paper describes it, so the port's score sits
  beside the authors' own number.
- **The scanned Alice**: the 1866 Macmillan printing of *Alice's Adventures in Wonderland*,
  scanned, with a page-by-page transcription that Wikisource volunteers have proofread twice.
  A real book on real paper, read one page at a time.

Each is run at full size (bf16) and with the smaller packs (8-bit, and the 4-bit and 6-bit
packs the gate uses), so the cost of compression is a number, not a guess.

Nothing here is a merge gate. A full run takes hours and is run by hand. No dataset content
is committed: only the scripts, the checksums and revision ids that pin the data, and the
scores.

## Results

Measured on 2026-12-10. The `base` runs are at the pinned engine commit `a07b5fe`; the
`gundam` and Alice runs were made at `4de96de`, and `a07b5fe` changes only how `base` resizes
a single page, so they stand (the gate's `gundam` rows are byte-identical across the two).
The per-run files are in [`bench/results/`](../bench/results/).

**In short.** On the one row the paper lets us check, the port scores a few points below the
authors (93.0% against about 95.5% over the same 100 pages), and the gap widens on the
densest pages. The tiled `gundam` mode, which the paper does not report on Fox, scores 95–96%
for both models. On a real scanned book both models read 99% of the words. Shrinking the
weights to 8-bit costs nothing measurable; DeepSeek's 4-bit pack costs about 2.5 points in
`base` mode and under 1 point in `gundam`; Unlimited's 6-bit pack costs nothing.

### Fox: DeepSeek-OCR `base` against the paper

Precision as Fox's script computes it (higher is better), by the number of DeepSeek tokens
in the page's ground truth.

| Text tokens | Pages | Paper (Small, 100 vision tokens) | This port, bf16 | 8-bit | 4-bit |
|---|---|---|---|---|---|
| 600-700 | 7 | 98.5% | 97.4% | 97.9% | 96.4% |
| 700-800 | 28 | 97.3% | 94.7% | 94.7% | 93.1% |
| 800-900 | 28 | 96.8% | 94.7% | 94.7% | 93.2% |
| 900-1000 | 14 | 96.8% | 94.8% | 94.8% | 93.7% |
| 1000-1100 | 11 | 91.5% | 89.4% | 89.5% | 83.2% |
| 1100-1200 | 8 | 89.8% | 84.9% | 87.4% | 82.8% |
| 1200-1300 | 4 | 87.1% | 81.4% | 78.8% | 69.4% |
| 600-1300 | 100 | — | 93.0% | 93.1% | 90.6% |

The paper's per-bucket numbers, weighted by its page counts, average 95.5%; it does not
print an overall figure. The port's gap is 1 point on the shortest pages and grows to about
6 on the longest, where the 100 vision tokens hold the most text each. Until `a07b5fe` the
port letterboxed the page into the 640² view where the reference stretches it, which cost
1.2 points overall and 6 on the longest pages (91.8% before). The rest is not explained:
missed words on these pages are mostly line-end hyphens joined, case and punctuation, and
footnote marks written as LaTeX, which the paper's caveat below also covers.

### Fox: every run

`gundam` tiles the page (a 1024² overview plus 640² crops), so it sees the text at a higher
resolution than `base`. Unlimited-OCR's `base` and `gundam` rows and DeepSeek's `gundam`
rows have no published counterpart.

| Model | Mode | Pack | 600-1300 precision | 600-1300 edit dist. | All 112 precision | All 112 edit dist. |
|---|---|---|---|---|---|---|
| deepseek | base | bf16 | 93.0% | 0.062 | 91.4% | 0.070 |
| deepseek | base | 8bit | 93.1% | 0.064 | 91.2% | 0.077 |
| deepseek | base | 4bit | 90.6% | 0.095 | 87.9% | 0.118 |
| deepseek | gundam | bf16 | 95.5% | 0.038 | 95.1% | 0.037 |
| deepseek | gundam | 8bit | 95.4% | 0.038 | 95.0% | 0.037 |
| deepseek | gundam | 4bit | 95.0% | 0.047 | 94.7% | 0.047 |
| unlimited | base | bf16 | 92.7% | 0.088 | 89.1% | 0.127 |
| unlimited | base | 8bit | 92.9% | 0.086 | 89.7% | 0.118 |
| unlimited | base | 6bit | 93.1% | 0.078 | 89.9% | 0.111 |
| unlimited | gundam | bf16 | 96.3% | 0.036 | 95.7% | 0.041 |
| unlimited | gundam | 8bit | 96.3% | 0.036 | 95.7% | 0.041 |
| unlimited | gundam | 6bit | 96.3% | 0.036 | 95.8% | 0.036 |

### The scanned Alice

One page at a time, `gundam`, 192 pages and 26,347 words. Word recall (higher is better) and
edit distance (lower is better), averaged over pages.

| Model | Pack | Word recall | Edit distance |
|---|---|---|---|
| deepseek | bf16 | 99.4% | 0.0017 |
| deepseek | 8bit | 99.4% | 0.0016 |
| deepseek | 4bit | 99.2% | 0.0027 |
| unlimited | bf16 | 99.0% | 0.0061 |
| unlimited | 8bit | 99.0% | 0.0062 |
| unlimited | 6bit | 99.0% | 0.0066 |

More than half the pages of every run (105 to 113 of 192) are read without a single
difference after normalisation. Unlimited-OCR's lower average comes almost entirely from
one page: scan page 111 (printed page 91), where the Cheshire Cat's dialogue is printed
inside the frame of an illustration and the model labels the whole region as an image, so it
returns 6 of the page's 61 words. Without that page
its recall is 99.5%. The pages both models miss most are scan page 57, the Mouse's tale set as a
winding tail, and scan page 123, verse under an illustration.

### What the smaller packs cost

Points lost against the same model's full-size (bf16) weights, on Fox's 600–1300-token pages
and the scanned Alice. 0.0 means a difference under 0.05 points.

| Model | Pack | Fox `base` | Fox `gundam` | Alice `gundam` |
|---|---|---|---|---|
| DeepSeek-OCR | 8-bit | +0.1 | −0.1 | 0.0 |
| DeepSeek-OCR | 4-bit (the app's) | −2.4 | −0.5 | −0.1 |
| Unlimited-OCR | 8-bit | +0.2 | 0.0 | 0.0 |
| Unlimited-OCR | 6-bit (the app's) | +0.4 | 0.0 | 0.0 |

8-bit is as good as full size for both models. DeepSeek's 4-bit pack loses most where the
page is shrunk hardest (`base`, one 640² view); with `gundam`'s higher-resolution tiles the
loss is half a point.

### Speed

A Fox page took 3–8 seconds on the test Mac (Apple silicon), depending on pack and
mode, measured on runs that had the machine to themselves; the bf16 `base` runs shared it
with the Alice runs and took longer. These are not tuned speed numbers.

## What is compared with what

| Benchmark | Here | Published | Comparable? |
|---|---|---|---|
| Fox, English pages with 600–1300 ground-truth tokens | DeepSeek-OCR `--mode base`, prompt `Free OCR.` | DeepSeek-OCR paper, Table 2, the 100-vision-token ("Small") column, per token bucket | Yes: same mode, prompt and page set |
| Fox, the same pages | DeepSeek-OCR `gundam`; Unlimited-OCR `gundam` and `base` | none | New numbers |
| Alice scan, 192 pages | both models, `gundam`, one page at a time | none | New numbers |

Only the model authors' own numbers for these two models are quoted. This is not a ranking
against other OCR models.

**Not reproduced.** The paper's Table 2 also has a 64-token ("Tiny", 512²) column, and its
other tables use 1024² ("Base"), 1280² ("Large") and the tiled "Gundam" settings. The port
has two reading modes, `gundam` and `base`, and `base` on a single page is the paper's Small
(640², 100 vision tokens; see [model-notes.md](model-notes.md)). Tiny, Base and Large have no
Swift counterpart, so they are not run. OmniDocBench, where Unlimited-OCR's own scores are
published, is a later stage.

## Method

### Fox

- **Data.** `focus_benchmark_test.zip` from the Fox benchmark's Hugging Face home
  (`ucaslcl/Fox_benchmark_data`), checked against a committed sha256. The English part is
  112 page images with their ground truth (`en_page_ocr.json`). Fox is licensed CC BY-NC-SA
  4.0, so none of it, and no model output on it, is committed.
- **Page set.** The paper tests "all English documents with 600-1300 tokens", counted with
  DeepSeek-OCR's tokenizer. `ocrduet --count-tokens` counts each ground truth with that
  tokenizer, including its start-of-text marker and without a chat template. That gives
  exactly 100 pages in buckets of 7, 28, 28, 14, 11, 8 and 4, the paper's page counts.
  Without the start marker one page moves across each of three bucket edges; the paper does
  not state its rule, so the count that reproduces its table is used.
- **Precision.** Fox's own scoring script (`eval_tools/eval_ocr_test.py` in `ucaslcl/Fox`),
  copied into `bench/score.py` with the standard library: words are split on whitespace, and
  "precision" is computed exactly as that script computes it. Because the script passes its
  arguments the other way round, its "precision" is the share of the distinct ground-truth
  words that appear in the output (a recall). It is reported under the paper's name because
  it is the number the paper's table uses; the paper does not define it, and an independent
  re-test (arXiv 2601.03714) used the same script. No normalisation, as in the script.
- **Edit distance.** Character edit distance divided by the longer string's length, also as
  in Fox's script. Lower is better.
- **Model markup.** Unlimited-OCR's default prompt, `document parsing.`, returns grounded
  layout: `<|det|>label [x1, y1, x2, y2]<|/det|>` before each region. These labels and boxes
  are removed before scoring, as DeepSeek-OCR's own evaluation script cleans its output, and
  each model keeps its registered prompt.
- **The paper's own caveat.** The paper notes that its output format "cannot completely
  match" Fox's ground truth, so its numbers understate the model. The same holds here, for
  both the paper's column and the port's.

### The scanned Alice

- **Data.** The Wikisource index *Lewis Carroll - Alice's Adventures in Wonderland.djvu*:
  228 scanned pages, 201 of them validated (proofread by two people), 27 blank or plates.
  `bench/alice-scan.json` pins the scan's sha1 as Wikimedia Commons reports it (the fetch
  refuses a different scan) and the revision id of every validated page's text, so a later
  edit on Wikisource cannot change a score. Page images come from Wikimedia's page renderer
  at 1920 px wide; a rendering is not guaranteed byte-stable, so each image's sha256 is
  recorded in the run, not enforced.
- **Pages scored.** The validated pages from Chapter I to the end that carry text: 192
  pages, 26,347 words. The title page, half-title and contents before Chapter I are not
  scored.
- **Reference text.** The page's wikitext reduced to what is printed: the `<noinclude>`
  parts are the running header and footer; every template used on these pages is handled
  (small capitals become capitals, a word split across two pages keeps the half each page
  prints, illustrations and spacing templates print nothing); a template not seen before is
  reduced to its last argument and counted in the report (none at the pinned revisions).
- **Normalisation, both sides.** Whitespace collapsed, a hyphen at a line end joined, curly
  quotes and dashes folded to plain ASCII.
- **Headers and footers.** The model's first and last lines are dropped when they match the
  page's printed header or footer closely (similarity 0.6, with digits ignored so a misread
  page number still matches). Unlimited prints the page number and the running title as two
  lines, so one or two lines are tried and the closer match wins.
- **Scores.** Word recall (the share of the page's words, counted with repeats, found in the
  output) and edit distance, per page and averaged.

### Running it

Everything lives under `$OCRDUET_BENCH_DIR` (default `~/.cache/ocr-duet/bench`), never in the
repository. The model packs come from the Hugging Face cache:

```bash
hf download mlx-community/DeepSeek-OCR-bf16
hf download mlx-community/DeepSeek-OCR-8bit
hf download mlx-community/Unlimited-OCR-bf16
hf download mlx-community/Unlimited-OCR-8bit
hf download mlx-community/DeepSeek-OCR-4bit
hf download mlx-community/Unlimited-OCR-6bit
```

`bench/run.sh` reads packs only from that cache and does not download them. The 4-bit
DeepSeek and 6-bit Unlimited packs are the app's; `fox-counts` uses the 4-bit pack's
tokenizer. Then:

```bash
python3 bench/fetch.py fox
python3 bench/fetch.py alice-scan
bench/run.sh fox-counts
bench/run.sh fox deepseek mlx-community/DeepSeek-OCR-bf16 base
python3 bench/score.py fox ~/.cache/ocr-duet/bench/runs/fox.deepseek.DeepSeek-OCR-bf16.base
```

`ocrduet --count-tokens` takes every argument up to the next option as a file, so put the files
last: `ocrduet --model deepseek --model-path <pack> --count-tokens a.txt b.txt`.

`bench/run.sh <fox|alice-scan> <deepseek|unlimited> <org/pack> <gundam|base>` builds the CLI,
links the benchmark's page images into a run folder in a fixed order, and runs
`ocrduet <images> --out-dir <run folder>`. Each page's text lands in its own `.md` file, written
whole when the page ends, so an interrupted run resumes where it stopped: run the same command
again. `run.json` in the run folder records the pack, its revision, the mode, the repository
commit and each page image's sha256; a run whose inputs differ refuses to resume.
`bench/score.py` writes `bench/results/<benchmark>.<model>.<pack>.<mode>.json`: the scores and
the `run.json` fields, nothing from the dataset.

`python3 bench/fetch.py pin-alice` regenerates `bench/alice-scan.json` from the live
Wikisource and Commons APIs; do that only to move to newer revisions, and say so in the commit.

`python3 -m unittest discover -s bench/tests -t .` tests every scoring and fetching rule on
made-up samples.

## Credits

- Fox: Liu et al., *Focus Anywhere for Fine-grained Multi-page Document Understanding*,
  [github.com/ucaslcl/Fox](https://github.com/ucaslcl/Fox); data CC BY-NC-SA 4.0.
- *Alice's Adventures in Wonderland* (Lewis Carroll, Macmillan, 1866): the scan is in the
  public domain; the transcription is by Wikisource contributors, CC BY-SA 4.0,
  [Index:Lewis Carroll - Alice's Adventures in Wonderland.djvu](https://en.wikisource.org/wiki/Index:Lewis_Carroll_-_Alice%27s_Adventures_in_Wonderland.djvu).
- Published scores: Wei et al., *DeepSeek-OCR: Contexts Optical Compression*,
  [arXiv 2510.18234](https://arxiv.org/abs/2510.18234), Table 2.
