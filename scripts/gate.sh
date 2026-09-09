#!/bin/bash
# gate.sh — the one canary command for this repo. Exit 0 = the pinned PR-473
# branch still transcribes correctly on every path the demo exercises:
#   1. sample.pdf per-page, BOTH models (ocrdemo --check with no --model)
#   2. multipage.pdf fused, Unlimited (--fused --check)
# Run after every `swift package update`.
set -u
cd "$(dirname "$0")/.."

fail=0
swift run -c release ocrdemo Fixtures/sample.pdf --check || fail=1
swift run -c release ocrdemo Fixtures/multipage.pdf --fused --check || fail=1

if [ "$fail" -eq 0 ]; then
    echo "[gate] PASS — per-page (both models) + fused all green" >&2
else
    echo "[gate] FAIL — see check output above" >&2
fi
exit "$fail"
