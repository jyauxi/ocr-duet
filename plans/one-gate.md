---
status: active
---

# Plan — one gate for both packs, every mode

## Goal

`./scripts/gate.sh` is the only end-to-end oracle for the PR-473 branch. It runs both packs
through every prompt mode the port registers or advertises, plus fused multipage, and each
fixture carries three things beside the image: the blessed Swift output the gate diffs
byte-for-byte, the Python mlx-vlm 0.6.6 output for the same pack and prompt, and a meta file
naming the pack revision, prompt, crop mode, token cap and the engine commit that produced
the Swift file. The gate prints, per fixture, PASS/FAIL against the Swift file and the line
distance to Python, and exits 0 only on byte-exact PASS everywhere. The standalone gold
harness in mlx-swift-lm's evidence tree is deleted once this gate reproduces its three
results. Evidence of done: gate exit 0 captured directly; a fixture table in README with one
row per pack × mode; `parseDetections` returns a non-zero count on every grounding fixture,
asserted by the gate.

## Approach

The engine's own tests, the mullev gold harness and this repo's gate all do the same thing:
run the model on an image and compare bytes. Only this one is an application, which is the
oracle John chose, so the other two fold into it. The engine's unit tests stay where they are;
they are the maintainer's and run in his CI.

**The matrix.** DeepSeek-OCR: `Free OCR.` (plain transcription) and
`<|grounding|>Convert the document to markdown.` (grounding, the mode the port ships an API
for and nothing has ever run end to end). Unlimited-OCR: `document parsing.` (grounded
layout) and `Multi page parsing.` fused. Crop mode gundam for single pages, base for fused,
as the packs' Python defaults do. The three mullev images (invoice-acme, dense-policy,
multipage-demo pages) join this repo's sample.pdf and multipage.pdf; table-quarterly and
receipt-green-valley come with them because Python grounding baselines already exist for
those two.

**Images, not only PDFs.** The Python baselines took PNGs directly. A PNG wrapped in a PDF
and re-rasterized is a different tensor, so the CLI accepts an image file as a one-page
document and hands it to the processor unchanged. PDFs keep the current render path.

**Same pack on both sides.** The gate resolves `mlx-community/DeepSeek-OCR-5bit` and
`majentik/Unlimited-OCR-MLX-6bit`; the existing DeepSeek Python baselines were made with the
4-bit pack. Parity against a different quantization is not parity, so the Python references
for this gate are regenerated with the 5-bit pack through mullev's
`scripts/parity/python_deepseekocr_baseline.sh` (mlx-vlm 0.6.6, temperature 0), and the
meta file records the pack revision. The 4-bit baselines stay in mullev as history.

**Parity is reported, not gated.** Swift and Python differ by a known handful of lines on
every fixture measured so far (10 on invoice-acme, 18 on dense-policy for Unlimited). The
gate fails only on drift from the blessed Swift file; a changed Swift file is a recorded
golden-regeneration event with its cause named in the commit, never a silent update. The
distance to Python is printed so a reviewer can see it move.

**Grounding asserts the parser.** For each DeepSeek grounding fixture the gate also runs
`DeepseekOCRSpecialTokens.parseDetections(from:)` over the output and requires at least one
box. That is the one place the port's advertised API meets the model's real output.

## Steps

1. **Measure grounding at the current engine head before anything else**, with the gold
   harness binary already built against `ba1800b`: DeepSeek-OCR-4bit (the pack the Python
   baselines used), grounding prompt on invoice-acme and table-quarterly, `Free OCR.` on
   receipt-green-valley. Compare byte-for-byte against mullev's earlier Swift outputs
   (`swift-deepseek-ocr-*.txt`) and by line distance against the Python baselines. Record
   under mlx-swift-lm's evidence tree, `harness/grounding/headba1800b/`. This answers
   whether the port's grounding output is sane before it is blessed anywhere.
2. **Image input.** `ocrduet <file>` accepts `.png` / `.jpg` as a one-page document;
   `OCRPipeline.transcribe` takes a `[CGImage]`-producing document abstraction instead of a
   PDF URL. Unit test for the file-type dispatch; tensor path verified through the CLI.
3. **Fixture layout.** `Fixtures/gold/<name>.png` (and the existing PDFs),
   `Fixtures/expected/<name>.<model>[.<mode>].txt` with the `#|` header the checker already
   strips, `Fixtures/python/<name>.<model>[.<mode>].txt` plus `.meta.json`. A committed
   `Fixtures/gold/MANIFEST.json` lists every fixture with pack, prompt, crop mode, token cap,
   sha256 of image and expected file, and the engine commit.
4. **Python references at the gate's packs.** Run mullev's baseline script with
   `MODEL_ID=mlx-community/DeepSeek-OCR-5bit` for the DeepSeek fixtures and the existing
   Unlimited script for the others; copy outputs and meta into `Fixtures/python/`.
5. **Bless the Swift outputs** at the engine head the pin will name after PR 473's push,
   one commit per fixture family, each naming the pack, prompt and engine commit. The three
   mullev images must reproduce `rewrite-reference/` byte-for-byte or the reason is named.
6. **The gate.** `scripts/gate.sh` iterates MANIFEST.json, runs each fixture with `--check`,
   prints the parity distance, runs the detection assertion on grounding fixtures, and exits
   0 only when everything passes. `gate-book.sh` stays separate (it is a 9-minute run).
7. **Retire the harness.** Delete `.claude/pr473-audit-evidence/harness/gold-harness-diag/`
   in mlx-swift-lm once step 6 reproduces its three results; update the memory entry that
   points at it and this repo's README, CLAUDE.md and STATE.md.
8. **Bump the pin** to the pushed PR-473 head and run the gate once more; that run is the
   receipt the PR comment cites.

## Open questions

- Which crop mode does mlx-vlm 0.6.6 use for a single DeepSeek-OCR image with no explicit
  setting? Step 1 tries gundam first and base if the earlier Swift output does not reproduce.
- Does the 5-bit pack's Python grounding output keep the same box coordinates as the 4-bit
  one, or does quantization move them? Step 4 answers it.
