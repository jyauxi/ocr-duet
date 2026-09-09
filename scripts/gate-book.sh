#!/bin/bash
# gate-book.sh — the full-book scan test (opt-in; ~5 min of generation).
# Scans the entire Alice in Wonderland (92 pages) through chunked fused
# Unlimited-OCR and diffs against the blessed expected output. Exit 0 = the
# pinned branch still transcribes a whole book correctly.
# The fast per-fixture gate is scripts/gate.sh; run this one before pushing
# anything that touches generation, caches, or the processor.
set -u
cd "$(dirname "$0")/.."

swift run -c release ocrdemo Fixtures/alice.pdf --fused --check
status=$?
if [ "$status" -eq 0 ]; then
    echo "[gate-book] PASS — full 92-page book scan matches expected" >&2
else
    echo "[gate-book] FAIL — see check output above" >&2
fi
exit "$status"
