# Accuracy benchmarks

How accurate the Swift port of DeepSeek-OCR and Unlimited-OCR is, measured three ways:

- **Fox**, the English page benchmark the DeepSeek-OCR paper reports in its Table 2. One row
  of that table can be run here exactly as the paper describes it, so the port's score sits
  beside the authors' own number.
- **The scanned Alice**: the 1866 Macmillan printing of *Alice's Adventures in Wonderland*,
  scanned, with a page-by-page transcription that Wikisource volunteers have proofread twice.
  A real book on real paper, read one page at a time.
- **OmniDocBench**, the document-parsing benchmark (text, tables, formulas and reading order
  on 1,651 real pages) where both model authors publish scores: Unlimited-OCR in its paper's
  Table 1, DeepSeek-OCR in its paper's Table 3. Each model is run with the evaluation
  settings its authors' own code uses (`ocrduet --authors-eval`), so the port's scores sit
  beside the published ones.

Each is run at full size (bf16) and with the smaller packs (8-bit, and the 4-bit and 6-bit
packs the gate uses), so the cost of compression is a number, not a guess.

Nothing here is a merge gate. A full run takes hours and is run by hand. No dataset content
is committed: only the scripts, the checksums and revision ids that pin the data, and the
scores.

## Results

All runs were made on one Mac: Apple M4 Max, macOS 27.2.1 (26B131), Xcode 27.2 (27B52),
Swift 6.4.2.

Fox and Alice's full-size (bf16) runs were made on 2026-12-15 at the pinned engine commit
`2821e99` (ocr-duet `053384f`). Their 8-bit, 6-bit and 4-bit runs are from 2026-12-10, before
the switch to Pillow's pixels: the `base` runs at `a07b5fe`, the `gundam` and Alice runs at
`4de96de` (`a07b5fe` changes only how `base` resizes a single page). The switch moved the
full-size scores by less than a point.
OmniDocBench's full-size runs were made on 2026-12-14 and 15 at the pinned engine commit
`2821e99` (ocr-duet `ab0e1c6`). The 8-bit, 6-bit and 4-bit runs were made from 2026-12-10
to 12 at `a07b5fe`, which prepared images with Core Image instead of Pillow's pixels: the
Unlimited runs at ocr-duet commit `1ff000d`, the DeepSeek runs at
`96b57a8` (its 8-bit and 4-bit `base` runs at `531d7f9`, which changes only `STATE.md`). The per-run files are in
[`bench/results/`](../bench/results/).

**In short.** On the one row the paper lets us check, the port scores a few points below the
authors (93.5% against about 95.5% over the same 100 pages), and the gap widens on the
densest pages. The tiled `gundam` mode, which the paper does not report on Fox, scores 95–96%
for both models. On a real scanned book both models read 99% of the words. Shrinking the
weights to 8-bit costs nothing measurable; DeepSeek's 4-bit pack costs about 2.5 points in
`base` mode and under 1 point in `gundam`; Unlimited's 6-bit pack costs nothing.
On OmniDocBench, Unlimited-OCR (`gundam`, full size) matches its paper on text, tables and
reading order (TEDS 90.8 against 90.9 on v1.5, 89.8 against 90.2 on v1.6). Measured on the
earlier engine, its 8-bit pack cost 0.2–0.6 TEDS points and its 6-bit pack 0.6–1.1. DeepSeek-OCR `base` (full size) matches its paper's Small row: overall
edit 0.221 against 0.221 on English pages, 0.268 against 0.284 on Chinese. Its `gundam`
matches mlx-vlm 0.8.0 on the same pack (0.134 against 0.133 on English pages, 0.186 against
0.190 on Chinese), both a little under the paper's Gundam row (0.127 and 0.181). Measured on the earlier engine
(`a07b5fe`), DeepSeek's 8-bit pack cost under 0.01 and its 4-bit pack 0.02–0.04 in `gundam`
and 0.03–0.07 in `base`.

### Fox: DeepSeek-OCR `base` against the paper

Precision as Fox's script computes it (higher is better), by the number of DeepSeek tokens
in the page's ground truth.

| Text tokens | Pages | Paper (Small, 100 vision tokens) | This port, bf16 | 8-bit | 4-bit |
|---|---|---|---|---|---|
| 600-700 | 7 | 98.5% | 97.7% | 97.9% | 96.4% |
| 700-800 | 28 | 97.3% | 94.7% | 94.7% | 93.1% |
| 800-900 | 28 | 96.8% | 95.0% | 94.7% | 93.2% |
| 900-1000 | 14 | 96.8% | 95.5% | 94.8% | 93.7% |
| 1000-1100 | 11 | 91.5% | 90.8% | 89.5% | 83.2% |
| 1100-1200 | 8 | 89.8% | 84.8% | 87.4% | 82.8% |
| 1200-1300 | 4 | 87.1% | 84.1% | 78.8% | 69.4% |
| 600-1300 | 100 | — | 93.5% | 93.1% | 90.6% |

The paper's per-bucket numbers, weighted by its page counts, average 95.5%; it does not
print an overall figure. The port's gap is 1 point on the shortest pages and grows to about
3–5 on the longest, where the 100 vision tokens hold the most text each. Until `a07b5fe` the
port letterboxed the page into the 640² view where the reference stretches it, which cost
1.2 points overall and 6 on the longest pages (91.8% before; 93.0% after it, at `a07b5fe`).
The bf16 column is at `2821e99`, the 8-bit and 4-bit columns at `a07b5fe`. The rest is not explained:
missed words on these pages are mostly line-end hyphens joined, case and punctuation, and
footnote marks written as LaTeX, which the paper's caveat below also covers.

### Fox: every run

`gundam` tiles the page (a 1024² overview plus 640² crops), so it sees the text at a higher
resolution than `base`. Unlimited-OCR's `base` and `gundam` rows and DeepSeek's `gundam`
rows have no published counterpart.

| Model | Mode | Pack | 600-1300 precision | 600-1300 edit dist. | All 112 precision | All 112 edit dist. |
|---|---|---|---|---|---|---|
| deepseek | base | bf16 | 93.5% | 0.060 | 91.6% | 0.074 |
| deepseek | base | 8bit | 93.1% | 0.064 | 91.2% | 0.077 |
| deepseek | base | 4bit | 90.6% | 0.095 | 87.9% | 0.118 |
| deepseek | gundam | bf16 | 95.6% | 0.037 | 95.2% | 0.037 |
| deepseek | gundam | 8bit | 95.4% | 0.038 | 95.0% | 0.037 |
| deepseek | gundam | 4bit | 95.0% | 0.047 | 94.7% | 0.047 |
| unlimited | base | bf16 | 92.4% | 0.107 | 90.1% | 0.136 |
| unlimited | base | 8bit | 92.9% | 0.086 | 89.7% | 0.118 |
| unlimited | base | 6bit | 93.1% | 0.078 | 89.9% | 0.111 |
| unlimited | gundam | bf16 | 96.3% | 0.036 | 95.6% | 0.042 |
| unlimited | gundam | 8bit | 96.3% | 0.036 | 95.7% | 0.041 |
| unlimited | gundam | 6bit | 96.3% | 0.036 | 95.8% | 0.036 |

### The scanned Alice

One page at a time, `gundam`, 192 pages and 26,347 words. Word recall (higher is better) and
edit distance (lower is better), averaged over pages.

| Model | Pack | Word recall | Edit distance |
|---|---|---|---|
| deepseek | bf16 | 99.3% | 0.0017 |
| deepseek | 8bit | 99.4% | 0.0016 |
| deepseek | 4bit | 99.2% | 0.0027 |
| unlimited | bf16 | 99.0% | 0.0068 |
| unlimited | 8bit | 99.0% | 0.0062 |
| unlimited | 6bit | 99.0% | 0.0066 |

The bf16 rows are at `2821e99`, the others at `4de96de`. More than half the pages of every
run (105 to 116 of 192) are read without a single
difference after normalisation. Unlimited-OCR's lower average comes almost entirely from
one page: scan page 111 (printed page 91), where the Cheshire Cat's dialogue is printed
inside the frame of an illustration and the model labels the whole region as an image, so it
returns 6 of the page's 61 words. Without that page
its recall is 99.5%. The page both models miss most is scan page 57, the Mouse's tale set as a
winding tail.

### OmniDocBench: Unlimited-OCR against its paper

`gundam`, full-size (bf16) weights, the authors' evaluation settings (`--authors-eval`).
Text and reading order are edit distances (lower is better); table TEDS and TEDS-S
(structure only) are tree-edit similarities × 100 (higher is better). One 1,651-page run
(v1.6) is scored as v1.6 and, on the 1,355 pages v1.5 holds, as v1.5.

| Version | Pages | | Text edit | Table TEDS | Table TEDS-S | Reading order |
|---|---|---|---|---|---|---|
| v1.5 | 1,355 | Paper (Table 1) | 0.038 | 90.93 | 94.07 | 0.045 |
| | | This port, bf16 | 0.040 | 90.79 | 94.52 | 0.043 |
| v1.6 | 1,651 | Paper (Table 1) | 0.042 | 90.16 | 93.32 | 0.129 |
| | | This port, bf16 | 0.040 | 89.85 | 93.30 | 0.128 |

Text and reading order match the paper to within 0.002. Tables match it to within a third of
a point (TEDS 0.14 under on v1.5 and 0.31 on v1.6; TEDS-S 0.45 over and 0.02 under). At
`a07b5fe`, with Core Image's pixels, tables scored about 1 point under. The paper's FormulaCDM and Overall
columns are not scored here (see "What is not compared").

### OmniDocBench: every run

Every metric the toolkit reports without CDM. Formula edit has no published counterpart.
Each row's file also holds the breakdowns by document type and language.

| Version | Model | Mode | Pack | Text edit | Formula edit | Table edit | Table TEDS | Table TEDS-S | Reading order | Results file |
|---|---|---|---|---|---|---|---|---|---|---|
| v1.5 | unlimited | gundam | bf16 | 0.040 | 0.184 | 0.076 | 90.79 | 94.52 | 0.043 | [json](../bench/results/omnidocbench-v1.5.unlimited.Unlimited-OCR-bf16.gundam.json) |
| v1.5 | unlimited | gundam | 8bit | 0.043 | 0.189 | 0.087 | 89.44 | 92.95 | 0.047 | [json](../bench/results/omnidocbench-v1.5.unlimited.Unlimited-OCR-8bit.gundam.json) |
| v1.5 | unlimited | gundam | 6bit | 0.041 | 0.180 | 0.092 | 89.09 | 92.48 | 0.045 | [json](../bench/results/omnidocbench-v1.5.unlimited.Unlimited-OCR-6bit.gundam.json) |
| v1.6 | unlimited | gundam | bf16 | 0.040 | 0.109 | 0.088 | 89.85 | 93.30 | 0.128 | [json](../bench/results/omnidocbench-v1.6.unlimited.Unlimited-OCR-bf16.gundam.json) |
| v1.6 | unlimited | gundam | 8bit | 0.043 | 0.105 | 0.094 | 88.92 | 92.43 | 0.131 | [json](../bench/results/omnidocbench-v1.6.unlimited.Unlimited-OCR-8bit.gundam.json) |
| v1.6 | unlimited | gundam | 6bit | 0.044 | 0.099 | 0.100 | 88.58 | 91.86 | 0.130 | [json](../bench/results/omnidocbench-v1.6.unlimited.Unlimited-OCR-6bit.gundam.json) |

The bf16 rows are at `2821e99`, the 8-bit and 6-bit rows at `a07b5fe`. On v1.6 the toolkit
fell back from its fast matcher on one page in the 8-bit run and on two in the 6-bit run,
from its table matcher on one table in the bf16 run, and hit its page time limit on one page
in the bf16 and 6-bit runs (`timeout_fallback_counts` in the file);
the v1.5 toolkit does not report this. The six DeepSeek runs (v1.0) are in the next section;
each file also holds the per-document-type breakdowns.

### OmniDocBench: DeepSeek-OCR against its paper

v1.0, 981 pages, edit distances (lower is better): overall (the mean of the four
categories), text, formula, table and reading order, English and Chinese pages apart, as the
paper's Table 3 prints them. `gundam` is set beside the paper's Gundam row and `base` (one
640² view, 100 vision tokens) beside its Small row.

| Mode | Pack | Lang. | Overall | Text | Formula | Table | Order | Results file |
|---|---|---|---|---|---|---|---|---|
| Paper, Gundam | | En | 0.127 | 0.043 | 0.269 | 0.134 | 0.062 | |
| Paper, Gundam | | Zh | 0.181 | 0.097 | 0.432 | 0.089 | 0.103 | |
| `gundam` | bf16 | En | 0.134 | 0.044 | 0.282 | 0.144 | 0.065 | [json](../bench/results/omnidocbench-v1.0.deepseek.DeepSeek-OCR-bf16.gundam.json) |
| `gundam` | bf16 | Zh | 0.186 | 0.101 | 0.443 | 0.093 | 0.109 | |
| `gundam` | 8bit | En | 0.141 | 0.051 | 0.303 | 0.146 | 0.065 | [json](../bench/results/omnidocbench-v1.0.deepseek.DeepSeek-OCR-8bit.gundam.json) |
| `gundam` | 8bit | Zh | 0.213 | 0.124 | 0.509 | 0.098 | 0.121 | |
| `gundam` | 4bit | En | 0.156 | 0.069 | 0.308 | 0.163 | 0.083 | [json](../bench/results/omnidocbench-v1.0.deepseek.DeepSeek-OCR-4bit.gundam.json) |
| `gundam` | 4bit | Zh | 0.250 | 0.172 | 0.546 | 0.132 | 0.150 | |
| Paper, Small | | En | 0.221 | 0.142 | 0.373 | 0.242 | 0.125 | |
| Paper, Small | | Zh | 0.284 | 0.24 | 0.53 | 0.159 | 0.205 | |
| `base` | bf16 | En | 0.221 | 0.128 | 0.389 | 0.245 | 0.120 | [json](../bench/results/omnidocbench-v1.0.deepseek.DeepSeek-OCR-bf16.base.json) |
| `base` | bf16 | Zh | 0.268 | 0.231 | 0.497 | 0.147 | 0.199 | |
| `base` | 8bit | En | 0.214 | 0.128 | 0.374 | 0.237 | 0.117 | [json](../bench/results/omnidocbench-v1.0.deepseek.DeepSeek-OCR-8bit.base.json) |
| `base` | 8bit | Zh | 0.291 | 0.242 | 0.553 | 0.169 | 0.198 | |
| `base` | 4bit | En | 0.294 | 0.257 | 0.416 | 0.301 | 0.200 | [json](../bench/results/omnidocbench-v1.0.deepseek.DeepSeek-OCR-4bit.base.json) |
| `base` | 4bit | Zh | 0.310 | 0.256 | 0.588 | 0.208 | 0.188 | |

The full-size rows are at `2821e99`, the 8-bit and 4-bit rows at `a07b5fe` (Core Image
pixels; see "Results"). Full-size `base` matches the Small row on English pages (overall
0.221 against 0.221) and beats it on Chinese (0.268 against 0.284), every category within
0.016 of the paper except Chinese formulas (0.497 against 0.530). Full-size `gundam` is 0.007 worse overall on English pages and 0.005 on
Chinese, most of it in formulas (0.013 and 0.011) and English tables (0.010).

Part of the text gap is the page images. 227 of v1.0's 981 images are smaller copies, about
2.8 times smaller on each side, of the same pages in v1.6 (newspapers and handwritten
notes). `gundam`'s tiles need that detail; `base` shrinks every page to 640² anyway. On
those 227 pages `gundam`'s text edit is 0.174 against 0.080 on the rest, `base`'s 0.489
against 0.116. Re-reading the 227 pages from the v1.6 images and scoring the whole set
again with the v1.0 ground truth (a one-off check at `a07b5fe`, before the switch to
Pillow's pixels, not a committed run) gives:

| Mode | Lang. | Overall | Text | Formula | Table | Order |
|---|---|---|---|---|---|---|
| `gundam`, sharp images | En | 0.136 | 0.052 | 0.279 | 0.149 | 0.062 |
| `gundam`, sharp images | Zh | 0.203 | 0.105 | 0.494 | 0.101 | 0.112 |
| `base`, sharp images | En | 0.216 | 0.137 | 0.378 | 0.232 | 0.118 |
| `base`, sharp images | Zh | 0.283 | 0.236 | 0.529 | 0.170 | 0.199 |

The sharper pages improved `gundam`'s text most (0.058 to 0.052 on English pages, 0.122 to
0.105 on Chinese) and left formulas and tables as they were.

The port matches mlx-vlm 0.8.0, the reference it is gated against. mlx-vlm read all 981 v1.0
pages in `gundam` mode with the same pack (bf16), prompt, repeat guard, length limit and tile
cap, scored by the same `score.py` (a one-off check, 2026-12-13, not a committed run; Python
runs no model in `bench/`):

| Run | Lang. | Overall | Text | Formula | Table | Order |
|---|---|---|---|---|---|---|
| Paper, Gundam | En | 0.127 | 0.043 | 0.269 | 0.134 | 0.062 |
| mlx-vlm 0.8.0 | En | 0.133 | 0.043 | 0.284 | 0.143 | 0.064 |
| This port, `2821e99` | En | 0.134 | 0.044 | 0.282 | 0.144 | 0.065 |
| This port, `a07b5fe` | En | 0.137 | 0.058 | 0.279 | 0.150 | 0.063 |
| Paper, Gundam | Zh | 0.181 | 0.097 | 0.432 | 0.089 | 0.103 |
| mlx-vlm 0.8.0 | Zh | 0.190 | 0.101 | 0.467 | 0.087 | 0.106 |
| This port, `2821e99` | Zh | 0.186 | 0.101 | 0.443 | 0.093 | 0.109 |
| This port, `a07b5fe` | Zh | 0.209 | 0.122 | 0.494 | 0.102 | 0.117 |

At `a07b5fe` the port scaled each page with Core Image, where mlx-vlm uses Pillow's bicubic
resize; it trailed mlx-vlm most on the 227 small pages, which `gundam` enlarges. `2821e99`
prepares the pages from their bytes with Pillow's bicubic, and the port now scores within
0.002 of mlx-vlm overall in English and 0.004 better in Chinese. Page by page, its text is
also closer to mlx-vlm's: on the first 307 pages the mean normalized edit distance between
the two outputs fell from 0.051 to 0.018. The remaining gap to the paper is shared with
mlx-vlm. Checked and ruled out: the prompt, the repeat guard, the length limit, the tile cap
and tile layout, which match DeepSeek's released evaluation code. The v1.0 toolkit fell back
from its text matcher on one page in four of the six runs (`timeout_fallback_counts` in the
file), and once in the mlx-vlm run.

Which OmniDocBench version DeepSeek used is our inference: Table 3 names none, but its other
rows match the v1.0 leaderboard exactly (Marker-1.7.1 0.296/0.497, Mathpix 0.191/0.364,
MinerU2.0 0.133/0.238, GOT-OCR 0.287/0.411), and v1.5 dropped the English/Chinese split.

### What the smaller packs cost

Points lost against the same model's full-size (bf16) weights, on Fox's 600–1300-token pages
and the scanned Alice. 0.0 means a difference under 0.05 points.

| Model | Pack | Fox `base` | Fox `gundam` | Alice `gundam` |
|---|---|---|---|---|
| DeepSeek-OCR | 8-bit | +0.1 | −0.1 | 0.0 |
| DeepSeek-OCR | 4-bit (the app's) | −2.4 | −0.5 | −0.1 |
| Unlimited-OCR | 8-bit | +0.2 | 0.0 | 0.0 |
| Unlimited-OCR | 6-bit (the app's) | +0.4 | 0.0 | 0.0 |

On OmniDocBench (Unlimited-OCR, `gundam`), the 8-bit pack against bf16: text edit
+0.002 on both versions, table TEDS −0.2 (v1.5) and −0.5 (v1.6), TEDS-S −0.2 and −0.6,
reading order +0.003 (worse); the 6-bit pack: text edit 0.000 (v1.5) and +0.003 (v1.6),
table TEDS −0.6 and −0.8, TEDS-S −0.7 and −1.1, reading order +0.001 and +0.002. On
OmniDocBench v1.0 (DeepSeek-OCR), overall edit distance against bf16, English and Chinese:
8-bit +0.004 and +0.004 in `gundam`, −0.008 and +0.006 in `base`; 4-bit (the app's) +0.019
and +0.041 in `gundam`, +0.072 and +0.025 in `base`.

8-bit is as good as full size for both models on Fox and Alice. DeepSeek's 4-bit pack loses most where the
page is shrunk hardest (`base`, one 640² view); with `gundam`'s higher-resolution tiles the
loss is half a point.

### Speed

A Fox page took 3–8 seconds on the test Mac (Apple M4 Max, macOS 27.2.1, Swift 6.4.2),
depending on pack and mode, measured on runs that had the machine to themselves; the bf16
`base` runs shared it with the Alice runs and took longer. These are not tuned speed numbers.

OmniDocBench wall-clock times, from the first page to the last (these are not tuned speed
numbers either):

| Run | Pages | Generation | Seconds a page | Scoring (v1.6 and v1.5) |
|---|---|---|---|---|
| Unlimited-OCR bf16 `gundam` | 1,651 | 3 h 32 min (2026-12-10 14:58–18:30 UTC) | 7.7 | 74 min |
| Unlimited-OCR 8bit `gundam` | 1,651 | 3 h 21 min (18:30–21:51 UTC) | 7.3 | 74 min |
| Unlimited-OCR 6bit `gundam` | 1,651 | 3 h 29 min (2026-12-10 21:51 to 12-11 16:42 UTC, less a 15 h 22 min stop) | 7.6 | 2 h 42 min |
| DeepSeek-OCR bf16 `gundam` | 981 | 1 h 39 min (2026-12-11 16:43–18:22 UTC) | 6.1 | 2 min (v1.0) |
| DeepSeek-OCR 8bit `gundam` | 981 | 1 h 14 min (18:22–19:35 UTC) | 4.5 | 2 min |
| DeepSeek-OCR 4bit `gundam` | 981 | 1 h 11 min (19:36–20:47 UTC) | 4.4 | 3 min |
| DeepSeek-OCR bf16 `base` | 981 | 4 h 55 min (2026-12-11 20:47 to 12-12 15:52 UTC, less a 14 h 10 min stop) | 18.0 | 3 min |
| DeepSeek-OCR 8bit `base` | 981 | 3 h 28 min (2026-12-12 15:56–19:24 UTC) | 12.7 | 2 min |
| DeepSeek-OCR 4bit `base` | 981 | 1 h 39 min (19:29–21:08 UTC) | 6.1 | 3 min |

None of these runs had the machine to itself: an Android emulator belonging to other work ran
throughout the first two, the bf16 run's scoring overlapped the first 74 minutes of the 8-bit
run, the 6-bit run's scoring and the bf16 and 8-bit `base` runs overlapped each other, and
other projects' builds ran at times. Each run went in 60-minute chunks, resuming where the
last stopped. In `base` most of the time goes to newspaper pages, where the model often
repeats a phrase until the 8,192-token length limit. 4-bit `base` finished faster than 8-bit:
the 8-bit run shared the machine with the heaviest load, and how many pages repeat differs by
pack; which counted more was not measured. The bf16 `base` time also includes a few minutes
stopped for other work.

## What is compared with what

| Benchmark | Here | Published | Comparable? |
|---|---|---|---|
| Fox, English pages with 600–1300 ground-truth tokens | DeepSeek-OCR `--mode base`, prompt `Free OCR.` | DeepSeek-OCR paper, Table 2, the 100-vision-token ("Small") column, per token bucket | Yes: same mode, prompt and page set |
| Fox, the same pages | DeepSeek-OCR `gundam`; Unlimited-OCR `gundam` and `base` | none | New numbers |
| Alice scan, 192 pages | both models, `gundam`, one page at a time | none | New numbers |
| OmniDocBench v1.5 and v1.6: text edit, table TEDS and TEDS-S, reading order | Unlimited-OCR `gundam`, `--authors-eval` (prompt `document parsing.`) | Unlimited-OCR paper (arXiv 2606.23050), Table 1 | Four of its six columns, under the settings stated here; parity with the authors' run is unverified |
| OmniDocBench v1.0, English and Chinese edit distances | DeepSeek-OCR `gundam` and `base`, `--authors-eval` (prompt `<\|grounding\|>Convert the document to markdown.`) | DeepSeek-OCR paper, Table 3, Gundam and Small rows | Yes, under the settings stated here |
| OmniDocBench: formula edit distance, the 8-bit and app packs, per-group breakdowns | as above | none | New numbers |

Only the model authors' own numbers for these two models are quoted. This is not a ranking
against other OCR models.

**Not reproduced.** The paper's Table 2 also has a 64-token ("Tiny", 512²) column, and its
other tables use 1024² ("Base"), 1280² ("Large") and the tiled "Gundam" settings. The port
has two reading modes, `gundam` and `base`, and `base` on a single page is the paper's Small
(640², 100 vision tokens; see [model-notes.md](model-notes.md)). Tiny, Base and Large have no
Swift counterpart, so they are not run.

**What is not compared, or not known.**

- **Formula CDM, and so Overall.** OmniDocBench scores formulas with CDM, which renders both
  formulas with LaTeX and compares the images. It needs TeX Live, ImageMagick 7 and
  Ghostscript (the toolkit's reference is a 13.65 GB Docker image), none of which is set up
  here. So Unlimited-OCR's FormulaCDM (92.61 on v1.5, 95.79 on v1.6) and Overall (93.23,
  93.92), which averages it in, are not set beside its paper. That is the next stage.
  Formula edit distance is reported instead, as a new number.
- **Unlimited-OCR's mode.** Its paper does not state which reading mode Table 1 used (it
  names Base only for a throughput figure). `gundam` is used here because it is the model
  card's single-image example. Unlimited's `base` is not run: its authors define it for one
  page as a 1024² view, and the port's single-page `base` is 640².
- **Parity with the authors' runs** is not verified. The settings are copied from each
  author's released evaluation code (below), but neither paper prints them all; DeepSeek's
  tile cap of 6 comes from its released config, not the paper.
- **DeepSeek's version** (v1.0) is our inference, as said above.
- Only the authors' own numbers are quoted: not OmniDocBench's leaderboard row for
  Unlimited-OCR, which is the benchmark team's run.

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

### OmniDocBench

- **Data.** `opendatalab/OmniDocBench` on Hugging Face at three pinned revisions, and its
  scoring toolkit from GitHub (`opendatalab/OmniDocBench`) at three pinned commits, one per
  version. [`bench/omnidocbench.json`](../bench/omnidocbench.json) holds every pin: each
  revision, the sha256 and page count of each version's ground truth, each toolkit commit and
  its tarball's sha256.

  | Version | Pages | Hub revision | Toolkit commit | Scored for |
  |---|---|---|---|---|
  | v1.6 | 1,651 | `aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec` | `ae0617a6d15daadc7f80ccb26dfee7f25503bca3` (`main`) | Unlimited-OCR |
  | v1.5 | 1,355 | `91fe284bbfacfa687959ae3eb00846ca852aa907` | `59b103c4b47d3a01fada83491585d6512a40c0bc` (`v1_5`) | Unlimited-OCR |
  | v1.0 | 981 | `f5f559bddf50e36f7f9899d842d0006f13ce8afc` | `337cc26965893db3ef53ddc119a6d6bb5bde096f` (`v1_0`) | DeepSeek-OCR |

  Every image is checked against the sha256 the Hub lists for it at that revision. The v1.5
  pages are 1,355 of the v1.6 pages with byte-identical images, so one v1.6 run is scored as
  both; v1.0 re-rendered 227 of its pages differently, so it is its own run. The data is "for
  research purposes only and not for commercial use", so none of it, no page name and no
  model output on it is committed. Each toolkit (Apache-2.0) is downloaded, not vendored, and
  installed into its own Python 3.10 environment from that version's exact pins. The toolkit
  loads no model, and scoring runs offline (`HF_HUB_OFFLINE=1`).
- **Each model's evaluation settings** (`ocrduet --authors-eval`), copied from the authors'
  own evaluation code; without the flag nothing changes. The CLI prints them on stderr and the
  run records them in `run.json` and in each results file.

  | | DeepSeek-OCR | Unlimited-OCR |
  |---|---|---|
  | Prompt | `<\|grounding\|>Convert the document to markdown.` | `document parsing.` |
  | Repetition guard (no repeated n-gram) | 40 tokens over a 90-token window, `<td>` and `</td>` exempt | 35 tokens over a 128-token window |
  | Total length (prompt plus output) | 8,192 tokens | 32,768 tokens |
  | Tile cap (`gundam`) | 6 | 32 (the pack's own) |
  | Source | `DeepSeek-OCR-vllm/config.py` and `run_dpsk_ocr_eval_batch.py` | the model card and `modeling_unlimitedocr.py` |

  The total length bounds prompt plus output, as the references do: once they reach it the
  next token is forced to end the page. The guard matters: on 20 sample pages without it,
  DeepSeek looped on one page (one line 598 times) and Unlimited on two.
- **Post-processing before scoring**, each copied from the authors' code: for DeepSeek, its
  batch script's `clean_formula`, removal of `<|ref|>…<|/ref|><|det|>…<|/det|>` pairs and
  `<center>` tags, and its blank-line folding; for Unlimited, the model card's `remove_det`
  (drop the `<|det|>` markers and `image` blocks).
- **Scores.** `bench/score.py` runs that version's `pdf_validation.py` end to end
  (`quick_match`; text, formula, table and reading-order edit distance, plus table TEDS on
  v1.5 and v1.6; no CDM; the version's default timeouts) and reads `metric_result.json` the
  way the toolkit's own result tables do: on v1.5 and v1.6 the page averages (`ALL_page_avg`)
  and TEDS × 100; on v1.0 each edit distance by language, with overall the mean of the four.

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

#### OmniDocBench

Needs `python3.10` on the `PATH` for the scoring toolkit, and about 4.4 GB under
`$OCRDUET_BENCH_DIR` (pages, ground truth and the three toolkit environments). The packs, at
the revisions these results used:

```bash
hf download mlx-community/Unlimited-OCR-bf16 --revision 6d9f675e3fa73dd49cd03f630868b1941c72803f
hf download mlx-community/Unlimited-OCR-8bit --revision 6d2a0677ec509c87b16eb18be4b761e6fb2830c6
hf download mlx-community/Unlimited-OCR-6bit --revision 81c32b22db25652dacb0276d8d208619d2c5d7c9
hf download mlx-community/DeepSeek-OCR-bf16 --revision 320479c70a9d235942d1bd55038184dc8630019b
hf download mlx-community/DeepSeek-OCR-8bit --revision 0e2b0e49226b5d9efc4799f4c5b1a5f423a90178
hf download mlx-community/DeepSeek-OCR-4bit --revision 4958b6b0d46d7dc3cf27556989dab659996ea426
```

`bench/run.sh` runs the snapshot the cache's `refs/main` points to, which a
`--revision` download does not move; in a fresh cache `hf download <pack> --revision <sha>`
followed by no other download of that pack leaves `refs/main` unset, and the runner then uses
the only snapshot. Each run records the revision it used in `run.json` (`pack_revision`),
and each results file carries it, so compare it with the line above before scoring. The
6-bit Unlimited and the DeepSeek revisions are the ones in the cache when the matrix started. Then fetch the data and the
toolkits:

```bash
python3 bench/fetch.py omnidocbench
```

The nine runs, in the order they were made. `bench/run.sh` passes `--authors-eval` for these
benchmarks, refuses to start from a checkout with uncommitted engine changes, and resumes an
interrupted run when the same command is run again (the runs here went in 60-minute chunks).
All nine have been run and scored.

```bash
bench/run.sh omnidocbench unlimited mlx-community/Unlimited-OCR-bf16 gundam
bench/run.sh omnidocbench unlimited mlx-community/Unlimited-OCR-8bit gundam
bench/run.sh omnidocbench unlimited mlx-community/Unlimited-OCR-6bit gundam
bench/run.sh omnidocbench-v1.0 deepseek mlx-community/DeepSeek-OCR-bf16 gundam
bench/run.sh omnidocbench-v1.0 deepseek mlx-community/DeepSeek-OCR-8bit gundam
bench/run.sh omnidocbench-v1.0 deepseek mlx-community/DeepSeek-OCR-4bit gundam
bench/run.sh omnidocbench-v1.0 deepseek mlx-community/DeepSeek-OCR-bf16 base
bench/run.sh omnidocbench-v1.0 deepseek mlx-community/DeepSeek-OCR-8bit base
bench/run.sh omnidocbench-v1.0 deepseek mlx-community/DeepSeek-OCR-4bit base
```

Score each run when it finishes. An `omnidocbench` run writes both its v1.6 and v1.5
results; an `omnidocbench-v1.0` run writes its v1.0 results.

```bash
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench.unlimited.Unlimited-OCR-bf16.gundam
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench.unlimited.Unlimited-OCR-8bit.gundam
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench.unlimited.Unlimited-OCR-6bit.gundam
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench-v1.0.deepseek.DeepSeek-OCR-bf16.gundam
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench-v1.0.deepseek.DeepSeek-OCR-8bit.gundam
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench-v1.0.deepseek.DeepSeek-OCR-4bit.gundam
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench-v1.0.deepseek.DeepSeek-OCR-bf16.base
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench-v1.0.deepseek.DeepSeek-OCR-8bit.base
python3 bench/score.py omnidocbench ~/.cache/ocr-duet/bench/runs/omnidocbench-v1.0.deepseek.DeepSeek-OCR-4bit.base
```

`bench/run.sh <benchmark> <model> <org/pack> <mode> --sample 5` runs only the first five
pages, into a separate `.sample5.<executable-checksum>` folder, to check the whole chain in minutes; its results
are not committed.

#### Checks

```bash
python3 -m unittest discover -s bench/tests -t .
```

```bash
swift test
```

```bash
scripts/gate.sh
```

The first tests every fetching and scoring rule on made-up samples, the second the CLI's
rules (the `--authors-eval` settings and the total-length stop among them), and the third
checks that the app's default output is byte-identical to the committed fixtures.

### Run MPDocBench-Parse

Use Python 3.10 for the isolated evaluator environment. Cache the model pack in the Hugging
Face Hub cache before starting.

```sh
python3 bench/fetch.py mpdocbench
bench/run.sh mpdocbench unlimited mlx-community/Unlimited-OCR-bf16 gundam
bench/run.sh mpdocbench deepseek mlx-community/DeepSeek-OCR-bf16 gundam
bench/run.sh mpdocbench unlimited-ocr-2 mlx-community/Unlimited-OCR-2-bf16 gundam
bench/run.sh mpdocbench deepseek-ocr-2 mlx-community/DeepSeek-OCR-2-bf16 gundam
python3 bench/score.py mpdocbench-probe "$RUN_DIR" <document-stem> <document-stem> <document-stem>
python3 bench/score.py mpdocbench "$RUN_DIR"
```

Use the run path printed by `bench/run.sh` for `RUN_DIR`. The probe takes the PDF stems of
three completed documents with cross-page text and table merges and figures. It reports
which features the evaluator matched and flags any with zero matches.

The download, images and pinned evaluator live in `$OCRDUET_BENCH_DIR/mpdocbench`. The
ModelScope archive supplies 409 of the 420 documents. For the 11 SlideVQA documents, sign in
to Hugging Face with an account that has accepted the dataset terms before fetching.
The scorer uses only documents with all their input pages present and reports the coverage.

Unlimited-OCR uses its shipping fused settings, including base views, 28-page chunks,
32,768 tokens per chunk and a 35-token no-repeat guard over a 1,024-token window. Documents
with 29 or 30 pages use two chunks. A document counts as cut short if any chunk reaches
its cap. DeepSeek-OCR runs each page with the grounding prompt and joins the saved pages
for scoring. The cut-short count is collected for fused runs.

Unlimited-OCR-2 uses one fused request per document, with `Multi page parsing.`,
1024² base views with `<PAGE>` markers, temperature 0, and a 16,384-token cap. The
model's fused settings disable the repetition guard and chunking. The scorer counts
documents that reach the cap from the single request recorded by `--stats-file`.
Baidu's [pinned document converter](https://github.com/baidu/Unlimited-OCR/blob/8dd699a59e36ed1eba6c28ba7d6f17e73fb0f925/utils/process_unlimitedOCR2.py)
joins cross-page continuations, renders grounded figures as Markdown images, and
keeps tables as HTML.

DeepSeek-OCR-2 runs page by page at temperature 0 with
`<|grounding|>Convert the document to markdown.` and an 8,192-token cap. The Swift
`gundam` processor uses a 1024² base view and 768² tiles with a one-to-six tile range.
The MPDocBench release uses the same sizes and maximum with a two-tile minimum.
The scorer joins pages in order and rewrites grounded image references into
`![](pageN_x1_y1_x2_y2.jpg)`.

Run directories under `$OCRDUET_BENCH_DIR/runs` end in the first eight hex digits of the
executable's SHA-256. Re-run the same command to resume with matching inputs. To reuse
a saved binary, append `--executable <path> --executable-sha256 <hex> --engine-commit <full-sha>`.
The engine commit can also come from a JSON file adjacent to the executable, named
`<executable-name>.json`, with matching `executable_sha256` and `engine_commit` fields.
Older run directories still work with the scorer.

The JSON result in `bench/results/` reports seven columns on the evaluator's native scale.
Formula CDM requires a separate environment, so Formula CDM and the Overall score that
includes it are omitted. The published Unlimited-OCR row used a 433-document set and an
unspecified prompt and page handling, so its numbers are for context only.

## Credits

- Fox: Liu et al., *Focus Anywhere for Fine-grained Multi-page Document Understanding*,
  [github.com/ucaslcl/Fox](https://github.com/ucaslcl/Fox); data CC BY-NC-SA 4.0.
- *Alice's Adventures in Wonderland* (Lewis Carroll, Macmillan, 1866): the scan is in the
  public domain; the transcription is by Wikisource contributors, CC BY-SA 4.0,
  [Index:Lewis Carroll - Alice's Adventures in Wonderland.djvu](https://en.wikisource.org/wiki/Index:Lewis_Carroll_-_Alice%27s_Adventures_in_Wonderland.djvu).
- OmniDocBench: Ouyang et al., *OmniDocBench: Benchmarking Diverse PDF Document Parsing
  with Comprehensive Annotations*, [arXiv 2412.07626](https://arxiv.org/abs/2412.07626);
  [github.com/opendatalab/OmniDocBench](https://github.com/opendatalab/OmniDocBench). The
  data is for research purposes only and not for commercial use; the toolkit is Apache-2.0.
- Published scores: Wei et al., *DeepSeek-OCR: Contexts Optical Compression*,
  [arXiv 2510.18234](https://arxiv.org/abs/2510.18234), Tables 2 and 3; Yin et al.,
  *Unlimited OCR Works*, [arXiv 2606.23050](https://arxiv.org/abs/2606.23050), Table 1.

## OCR-2 bf16 on OmniDocBench

DeepSeek-OCR-2 uses [OmniDocBench v1.5](https://arxiv.org/abs/2601.20552)
and the `mlx-community/DeepSeek-OCR-2-bf16` pack. The author's batch recipe uses the
grounding prompt, 40-gram masking over 90 tokens with table-cell exemptions, and an
8,192 generated-token cap. The Swift run uses the mlx-vlm 0.8.0 processor geometry,
including its one-tile minimum. The authors' vLLM recipe sets two as its minimum.

Unlimited-OCR-2 uses [OmniDocBench v1.6](https://arxiv.org/abs/2610.39308) and
`mlx-community/Unlimited-OCR-2-bf16`. The Swift run uses the author's single-page
35-gram and 128-token repetition window, page-layout prompt, and 20,000-token page cap
from the published serving recipe. The scorer reads the `<PAGE>` and `<BLOCK>` grammar,
preserves table HTML, and preserves block order on each independently generated page.

Each result pairs the Swift score with the paper score.

| Model | Dataset | Pages | Text edit ↓ | Table TEDS ↑ | TEDS-S ↑ | Reading order ↓ |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| DeepSeek-OCR-2 | v1.5 | 1,355 | 0.0505 / 0.048 | 87.69 / 87.75 | 92.00 / 92.06 | 0.0592 / 0.057 |
| Unlimited-OCR-2 | v1.6 | 1,651 | 0.0397 / 0.038 | 89.67 / 89.60 | 92.77 / 92.70 | 0.1284 / 0.128 |

The English-first Unlimited-OCR-2 run scored all 755 v1.6 pages whose ground truth labels the
page language as English. Swift scored 0.0294 text edit distance, 83.43 table TEDS, 87.98
structure-only TEDS, and 0.0943 reading-order edit distance. The full run reuses the same outputs.
[English subset result](../bench/results/omnidocbench-v1.6.unlimited-ocr-2.Unlimited-OCR-2-bf16.gundam.english.json)

Both bf16 packs completed the one-page smoke on `PPT_1001115_eng_page_003.png`.
The pack revisions are `9946f9ac306378a3e6a86cad7d7f8be8e536f092` (DeepSeek-OCR-2)
and `850d1e483f5a82a0597f0a45aac31b07ba840df2` (Unlimited-OCR-2).
Both runs used engine `56d3e8ad` and greedy generation. The CLI prints the model's
default `8bit` display label. The resolved snapshot paths and safetensors headers
identify the evaluated weights as bf16.

| Pack | File | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| DeepSeek-OCR-2-bf16 | `config.json` | 3,067 | `32142c491aaef01ee2c35a45bebd618306555448c79cecd5c8de5ed585bb1fb0` |
| DeepSeek-OCR-2-bf16 | `model-00001-of-00002.safetensors` | 5,349,441,421 | `77ad1f844fcbe678ea6f80ffa2089d67d7b9914e96effdc78458cb9a1590f672` |
| DeepSeek-OCR-2-bf16 | `model-00002-of-00002.safetensors` | 1,428,876,643 | `f24d32b6611969ac57246df0297e543b2e9530d10ba9ebb281c58097d606caca` |
| Unlimited-OCR-2-bf16 | `config.json` | 6,685 | `7b306db5229b0fee36059f778cc4538702223323054b56e40df822cde081ba6c` |
| Unlimited-OCR-2-bf16 | `model-00001-of-00002.safetensors` | 5,247,030,176 | `1dde15597f56b6416eca589a38759a253369456b5f1a7de72de65952bd7f225e` |
| Unlimited-OCR-2-bf16 | `model-00002-of-00002.safetensors` | 1,433,142,079 | `c026f79748721d0b5a9ebb1dd5b2176802b396278e8dcd649598d377af7a4208` |

The local toolkit records table TEDS and edit-distance metrics. The papers report formula
CDM in their overall scores, which this evaluation setup omits.

```sh
HF_HUB_OFFLINE=1 taskpolicy -a bench/run.sh omnidocbench-v1.5 deepseek-ocr-2 mlx-community/DeepSeek-OCR-2-bf16 gundam
HF_HUB_OFFLINE=1 taskpolicy -a bench/run.sh omnidocbench unlimited-ocr-2 mlx-community/Unlimited-OCR-2-bf16 gundam
```

- DeepSeek-OCR-2 v1.5: display formula edit distance 0.194, table edit distance 0.101, structure-only TEDS 92.00. [Result record](../bench/results/omnidocbench-v1.5.deepseek-ocr-2.DeepSeek-OCR-2-bf16.gundam.json)

- Unlimited-OCR-2 v1.6: display formula edit distance 0.109, table edit distance 0.093, structure-only TEDS 92.77. [Result record](../bench/results/omnidocbench-v1.6.unlimited-ocr-2.Unlimited-OCR-2-bf16.gundam.json)

The toolkit also scored the Unlimited-OCR-2 outputs on the byte-identical v1.5 image subset.
[Unlimited-OCR-2 v1.5 result](../bench/results/omnidocbench-v1.5.unlimited-ocr-2.Unlimited-OCR-2-bf16.gundam.json)

The runs record engine `56d3e8ad`. The app pins `b6f8aec7` for the current 14-row fixture gate.
The benchmark kept the verified Xcode 27.2 release executable after the host’s Xcode 27.3 update. Its SHA-256 is `66c07915b25544ee4b38e0799481d4ace45732eb7b0fcd6f9540b5c9ec56993e`.

The benchmark commands above use the datasets and outputs under `OCRDUET_BENCH_DIR`.
Scoring runs `taskpolicy -a python3 bench/score.py omnidocbench <run-dir>` on each
completed run. For resumptions, the generation runner verified the executable checksum
and the checked-out app source and dependency tree IDs before reusing the executable.

| Run record | Value |
| --- | --- |
| Toolchain | macOS 27.2.1 (26B131), release compiler Xcode 27.2 (27B52) and Swift 6.4.2. The host updated to Xcode 27.3 (27C47) during the run. |
| Dependencies | mlx-swift 0.33.1 at `4838dd67987ffb10bfa75005cdf5f8766171d3e8`, MLX at `cfc675e9e59cb6ee29a647cf8fe87ef844eff879`. Each result contains the app and engine commit. |
| Input | The scorer verifies the pinned ground-truth SHA-256 and the runner verifies every page image. Each result includes the image-manifest digest. Prompt token counts and token hashes were not recorded for the sweeps. |
| Decoding | Temperature 0 with the default greedy sampler and default prefill schedule. Page caps, prompts, tile caps and repetition settings are in the result JSON. |
| Runtime | One page per generation. Command-buffer counts and wired-memory usage were not recorded. |
| Run order | DeepSeek-OCR-2 v1.5, then Unlimited-OCR-2 v1.6 with the English subset scored first. Each full dataset was scored once. |
| Power | AC power. The Unlimited full-run start and final check recorded no thermal or performance warning. Thermal samples for each page were not recorded. |
| Evidence | The score JSON records the completed page count, pinned scorer, settings, scores and any scorer time-out fallbacks. |
