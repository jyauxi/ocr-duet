# two-pane — UI evidence (OCR Duet)

Captured 2026-09-10 (rename to OCR Duet) against branch head `7ee04c6` via `~/.claude/scripts/ui-shot.sh`
(window-ID capture). The two flows are deliberately different — that difference is the
demo. Reproduce with the launch-arg seam (routes through the same `open(_:)`/`start()`
as the drop handler and Run button):

- `duet-empty-state.png` — launch state: title and drop-target copy name BOTH models
  and their flows explicitly. `swift run OCRDuetApp`
- `deepseek-per-page-two-blocks.png` — DeepSeek user-paced flow after OCRing pages 1–2
  of `Fixtures/multipage.pdf`: two chat blocks ("Page N — DeepSeek-OCR 5bit (gundam)"),
  page bar on 2 of 3. `swift run OCRDuetApp Fixtures/multipage.pdf --auto-pages 2`
- `unlimited-fused-mid-stream.png` — fused job mid-generation: left pane auto-advanced
  to Page 2 of 3 on the stream's `<PAGE>` marker while the Page 2 block is still
  streaming. `swift run OCRDuetApp Fixtures/multipage.pdf --model unlimited`
- `unlimited-fused-complete.png` — same run finished: three blocks, left pane on 3 of 3.

Update these in the same commit as any UI change (global CLAUDE.md rule).
