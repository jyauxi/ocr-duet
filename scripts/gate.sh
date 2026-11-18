#!/bin/bash
# gate.sh — the one canary command for this repo. Exit 0 = the pinned PR-473
# branch still produces, byte for byte, the blessed output for every fixture in
# Fixtures/MANIFEST.json: both packs, every registered prompt mode, DeepSeek
# grounding (with the port's own detection parser asserted), and fused multipage.
# A row with a "pack" (org/name@revision) runs that pack from the Hugging Face cache.
# A row with a "skip" reason in the manifest prints SKIP and is not run (its blessed
# output waits on a pin move). Each row also prints the line distance to the Python mlx-vlm reference beside
# the expected file — reported, never gated. Run after every dependency change.
set -u
cd "$(dirname "$0")/.."

swift build -c release || exit 70
BIN=.build/release/ocrduet
TMP="$(mktemp -d)"
fail=0
printf '%-36s %-6s %8s %s\n' fixture result parity note
# Fields are read on 0x1F: a tab is IFS whitespace, so `read` would collapse the empty
# fields between two tabs (a row with no python reference) and shift the rest.
while IFS=$'\037' read -r name input model fused detect expected python prompt pack; do
    args=("$input" --model "$model" --check --expected "$expected")
    # A row that names a "pack" runs that exact pack revision from the Hub cache.
    if [ "${pack#MISSING:}" != "$pack" ]; then
        fail=1
        printf '%-36s %-6s %8s %s\n' "$name" FAIL - "pack ${pack#MISSING:} is not in the Hub cache"
        continue
    fi
    [ -n "$pack" ] && args+=(--model-path "$pack")
    [ "$fused" = 1 ] && args+=(--fused)
    [ "$detect" = 1 ] && args+=(--require-detections)
    [ -n "$prompt" ] && args+=(--prompt "$prompt")
    "$BIN" "${args[@]}" > "$TMP/$name.txt" 2> "$TMP/$name.err"
    rc=$?
    note=""
    if [ "$rc" -ne 0 ]; then
        fail=1
        note="$(grep -i 'first divergence\|FAIL\|error' "$TMP/$name.err" | tail -1 | sed 's/^\[ocrduet\] //')"
    fi
    parity="-"
    [ -n "$python" ] && [ -f "$python" ] && parity="$(/usr/bin/python3 scripts/parity.py "$python" "$TMP/$name.txt")"
    printf '%-36s %-6s %8s %s\n' "$name" "$([ "$rc" -eq 0 ] && echo PASS || echo FAIL)" "$parity" "$note"
done < <(/usr/bin/python3 scripts/fixture-args.py | tr '\t' '\037')
skipped=0
while IFS=$'\t' read -r name reason; do
    printf '%-36s %-6s %8s %s\n' "$name" SKIP - "$reason"
    skipped=$((skipped + 1))
done < <(/usr/bin/python3 scripts/fixture-args.py --skipped)

rm -rf "$TMP"
if [ "$fail" -eq 0 ]; then
    echo "[gate] PASS — every row run is byte-identical to Fixtures/expected/ ($skipped skipped)" >&2
else
    echo "[gate] FAIL — see the rows above" >&2
fi
exit "$fail"
