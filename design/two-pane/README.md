# two-pane — UI evidence

Captured 2026-09-08 against branch head `7ee04c6` via `~/.claude/scripts/ui-shot.sh`
(window-ID capture). Reproduce: `swift run OCRDemoApp Fixtures/sample.pdf [--model unlimited]`
— the launch argument routes through the same `open(_:)` as the drop handler.

- `deepseek-mid-stream.png` — right pane mid-generation (text stops at "Numbers"),
  left pane showing the dropped PDF. DeepSeek-OCR 5bit, gundam.
- `deepseek-complete.png` — same run at completion; full plain-text transcription.
- `unlimited-complete.png` — Unlimited-OCR 6bit at completion; `<|det|>`-structured
  transcription (leading untagged header line is the model's deterministic quirk on a
  headerless page).

Update these in the same commit as any UI change (global CLAUDE.md rule).
