#!/usr/bin/env bash
# Run from any directory. Fetch the benchmark first with bench/fetch.py.
# For Fox, run bench/run.sh fox-counts before scoring; it needs the cached DeepSeek-OCR-4bit pack.
# After OCR completes, run python3 bench/score.py <benchmark> <run dir>.
set -euo pipefail

cd "$(dirname "$0")/.."

usage() {
    echo "Usage: bench/run.sh <fox|alice-scan> <deepseek|unlimited> <org/pack> <gundam|base>"
    echo "       bench/run.sh fox-counts"
    exit 2
}

snapshot() {
    python3 -B - "$1" <<'PY'
import os
from pathlib import Path
import sys

pack = sys.argv[1]
hf_home = Path(os.environ.get("HF_HOME") or "~/.cache/huggingface").expanduser()
hub = Path(os.environ.get("HF_HUB_CACHE") or hf_home / "hub").expanduser()
directory = hub / ("models--" + pack.replace("/", "--"))
snapshots = directory / "snapshots"
ref = directory / "refs" / "main"
if ref.is_file():
    choices = [snapshots / ref.read_text(encoding="utf-8").strip()]
else:
    choices = sorted(path for path in snapshots.glob("*") if path.is_dir())
if len(choices) != 1 or not choices[0].is_dir():
    sys.exit(f"No unambiguous cached snapshot for {pack}. Cache the pack first.")
print(choices[0].absolute())
PY
}

build_cli() {
    swift build -c release --product ocrduet >&2
    bin="$(swift build -c release --show-bin-path)/ocrduet"
}

if [[ $# == 1 && "$1" == fox-counts ]]; then
    fox_dir="$(python3 -B -c 'from bench.fetch import data_root; print(data_root() / "fox")')"
    # Always recount: it takes seconds, and a kept file would hide a tokenizer change.
    counts="$fox_dir/counts.tsv"
    pack_dir="$(snapshot mlx-community/DeepSeek-OCR-4bit)"
    python3 -B - "$fox_dir" <<'PY'
from pathlib import Path
import sys

from bench.fetch import atomic_output
from bench.score import fox_pages

root = Path(sys.argv[1])
for stem, (_, text) in fox_pages(root).items():
    with atomic_output(root / "ground-truth" / f"{stem}.txt") as output:
        output.write(text.encode("utf-8"))
PY
    build_cli
    temporary="$(mktemp "$fox_dir/counts.XXXXXXXX")"
    trap 'rm -f -- "$temporary"' EXIT
    "$bin" --model deepseek --model-path "$pack_dir" --count-tokens \
        "$fox_dir"/ground-truth/*.txt > "$temporary"
    mv -- "$temporary" "$counts"
    printf '%s\n' "$counts"
    exit 0
fi

[[ $# == 4 ]] || usage
benchmark="$1"
model="$2"
pack="$3"
mode="$4"
case "$benchmark" in fox|alice-scan) ;; *) usage ;; esac
case "$model" in deepseek|unlimited) ;; *) usage ;; esac
case "$mode" in gundam|base) ;; *) usage ;; esac
[[ "$pack" =~ ^[a-zA-Z0-9_-]+/[a-zA-Z0-9_-][a-zA-Z0-9._-]*$ ]] || usage

pack_dir="$(snapshot "$pack")"
commit="$(git rev-parse HEAD)"
run_dir="$(python3 -B - "$benchmark" "$model" "$pack" "$mode" "$commit" "$pack_dir" <<'PY'
from datetime import datetime, timezone
from pathlib import Path
import sys

from bench.fetch import data_root, read_json, sha256, write_json
from bench.runmeta import same_run_inputs
from bench.score import alice_pages, fox_pages

benchmark, model, pack, mode, commit, pack_dir = sys.argv[1:]
root = data_root()
run = root / "runs" / f"{benchmark}.{model}.{pack.split('/')[-1]}.{mode}"
if benchmark == "fox":
    images = [image for image, _ in fox_pages(root / benchmark).values()]
else:
    images = [page.image for page in alice_pages(root / benchmark).values()]
if not images:
    sys.exit(f"No benchmark images selected for {benchmark}")

expected = {
    "benchmark": benchmark,
    "model": model,
    "pack": pack,
    "mode": mode,
    "ocrduet_commit": commit,
    "pack_revision": Path(pack_dir).name,
    "image_sha256": {image.name: sha256(image) for image in images},
}
metadata = run / "run.json"
if metadata.exists():
    previous = read_json(metadata)
    if not same_run_inputs(previous, expected):
        sys.exit(f"Run inputs differ from {metadata}. Move the old run before starting another.")
else:
    if any(run.glob("*.md")):
        sys.exit(f"Existing OCR output has no run.json in {run}")
    write_json(metadata, {**expected, "date": datetime.now(timezone.utc).isoformat()})

links = run / "images"
links.mkdir(exist_ok=True)
if {link.name for link in links.iterdir()} - expected["image_sha256"].keys():
    sys.exit(f"Unexpected page images in {links}")
for image in images:
    link = links / image.name
    try:
        link.symlink_to(image)
    except FileExistsError:
        if not link.is_symlink() or link.readlink() != image:
            sys.exit(f"Conflicting benchmark image link: {link}")
print(run)
PY
)"

build_cli
"$bin" "$run_dir/images" --model "$model" --model-path "$pack_dir" \
    --mode "$mode" --out-dir "$run_dir"
printf '%s\n' "$run_dir"
