# two-pane — UI evidence (OCR Duet)

Captured 2026-09-10 (rename to OCR Duet) against the pinned branch at `53b39ef`. The two
flows are deliberately different — that difference is the demo.

To reproduce a shot, run the command under it and capture the app window with macOS's own
`screencapture`, which needs nothing that is not already on your Mac:

```bash
screencapture -o -w shot.png   # then click the OCR Duet window
```

Each command below uses the launch-arg seam, which routes through the same
`open(_:)`/`start()` as the drop handler and the Run button:

- `duet-empty-state.png` — launch state: title and drop-target copy name BOTH models
  and their flows explicitly. `swift run OCRDuetApp`
- `deepseek-per-page-two-blocks.png` — DeepSeek user-paced flow after OCRing pages 1–2
  of `Fixtures/multipage.pdf`: two chat blocks ("Page N — DeepSeek-OCR 5bit (gundam)";
  the label now reads 4bit since the pack switch, screenshots predate it),
  page bar on 2 of 3. `swift run OCRDuetApp Fixtures/multipage.pdf --auto-pages 2`
- `unlimited-fused-mid-stream.png` — fused job mid-generation: left pane auto-advanced
  to Page 2 of 3 on the stream's `<PAGE>` marker while the Page 2 block is still
  streaming. `swift run OCRDuetApp Fixtures/multipage.pdf --model unlimited`
- `unlimited-fused-complete.png` — same run finished: three blocks, left pane on 3 of 3.
- `unlimited-download-progress.png` — first-run model download (2026-09-10, re-captured
  after the byte-count fix): labelled bar, live byte counts against the real Hub, and the
  note that Cancel stops it. Captured by hiding the local packs so resolution had to fall
  through to the Hub:
  `OCRDUET_MODELS_DIR=$(mktemp -d) HF_HUB_CACHE=$(mktemp -d) swift run -c release
  OCRDuetApp Fixtures/multipage.pdf --model unlimited`, screenshotted a few seconds in,
  then stopped (the partial download was deleted).

Update these in the same commit as any UI change.
