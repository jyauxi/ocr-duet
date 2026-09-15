#!/bin/bash
# bless.sh <fixture-name> — run one manifest fixture and write its expected file,
# with the header --check strips. Blessing is deliberate: run it only when the
# output changed for a reason you can name in the commit message, and name it.
set -u
cd "$(dirname "$0")/.."
[ $# -eq 1 ] || { echo "usage: scripts/bless.sh <fixture-name>" >&2; exit 64; }
row="$(/usr/bin/python3 scripts/fixture-args.py "$1")"
[ -n "$row" ] || { echo "no fixture named $1 in Fixtures/MANIFEST.json" >&2; exit 65; }
IFS=$'\t' read -r name input model fused detect expected python prompt <<< "$row"
swift build -c release || exit 70
args=("$input" --model "$model")
[ "$fused" = 1 ] && args+=(--fused)
[ "$detect" = 1 ] && args+=(--require-detections)
[ -n "$prompt" ] && args+=(--prompt "$prompt")
out="$(mktemp)"
.build/release/ocrduet "${args[@]}" > "$out" || { echo "[bless] run failed; nothing written" >&2; exit 1; }
{
    printf '#| Command: swift run -c release ocrduet %s\n' "$(printf '%q ' "${args[@]}" | sed 's/ $//')"
    printf '#| Blessed output for `--check`. Lines starting with "#|" are notes and are stripped\n'
    printf '#| before the byte-exact diff; everything below this header is verbatim model output.\n'
    printf '#| Engine: %s\n' "$(/usr/bin/python3 -c 'import json;print(json.load(open("Fixtures/MANIFEST.json"))["engine"])')"
    cat "$out"
} > "$expected"
rm -f "$out"
echo "[bless] wrote $expected" >&2
