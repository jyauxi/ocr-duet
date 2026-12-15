#!/usr/bin/env bash
# Run from any directory. Fetch the benchmark first with bench/fetch.py.
# For Fox, run bench/run.sh fox-counts before scoring; it needs the cached DeepSeek-OCR-4bit pack.
# After OCR completes, run python3 bench/score.py <benchmark> <run dir>.
set -euo pipefail

cd "$(dirname "$0")/.."

usage() {
    echo "Usage: bench/run.sh <fox|alice-scan|omnidocbench|omnidocbench-v1.0|omnidocbench-v1.5> <deepseek|unlimited|deepseek-ocr-2|unlimited-ocr-2> <org/pack> <gundam|base> [--sample <n>]"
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

sample=""
if [[ $# == 6 && "$5" == --sample && "$6" =~ ^[1-9][0-9]*$ ]]; then
    sample="$6"
elif [[ $# != 4 ]]; then
    usage
fi
benchmark="$1"
model="$2"
# Fox and Alice score every page of their set, so a sample of them could not be scored.
[[ -z "$sample" || "$benchmark" == omnidocbench || "$benchmark" == omnidocbench-v1.0 || "$benchmark" == omnidocbench-v1.5 ]] || usage
pack="$3"
mode="$4"
case "$benchmark" in fox|alice-scan|omnidocbench|omnidocbench-v1.0|omnidocbench-v1.5) ;; *) usage ;; esac
case "$model" in deepseek|unlimited|deepseek-ocr-2|unlimited-ocr-2) ;; *) usage ;; esac
case "$benchmark:$model" in fox:*-ocr-2|alice-scan:*-ocr-2) usage ;; esac
case "$mode" in gundam|base) ;; *) usage ;; esac
[[ "$pack" =~ ^[a-zA-Z0-9_-]+/[a-zA-Z0-9_-][a-zA-Z0-9._-]*$ ]] || usage

pack_dir="$(snapshot "$pack")"
commit="$(git rev-parse HEAD)"
run_dir="$(python3 -B - "$benchmark" "$model" "$pack" "$mode" "$commit" "$pack_dir" "$sample" <<'PY'
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys

from bench.fetch import data_root, read_json, sha256, verify_sha256, write_json
from bench.runmeta import OMNIDOCBENCH_GENERATION_VERSION, OMNIDOCBENCH_NAMES, same_run_inputs
from bench.score import alice_pages, fox_pages

benchmark, model, pack, mode, commit, pack_dir, sample_arg = sys.argv[1:]
sample = int(sample_arg) if sample_arg else None
root = data_root()
run = root / "runs" / f"{benchmark}.{model}.{pack.split('/')[-1]}.{mode}"
omnidoc = benchmark in OMNIDOCBENCH_NAMES
if omnidoc:
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all", "--",
         "Sources/", "Package.swift", "Package.resolved"],
        text=True,
    )
    if dirty:
        sys.exit(f"OmniDocBench requires clean Sources/, Package.swift and Package.resolved:\n{dirty}")
    pins = read_json(Path("Package.resolved"))["pins"]
    engine_commit = next((pin["state"].get("revision") for pin in pins
                          if pin["identity"] == "mlx-swift-lm"), None)
    if not engine_commit:
        sys.exit("No mlx-swift-lm revision in Package.resolved.")
    code_tree = " ".join(subprocess.check_output(
        ["git", "rev-parse", "HEAD:Sources", "HEAD:Package.swift", "HEAD:Package.resolved"],
        text=True,
    ).split())
    version = OMNIDOCBENCH_GENERATION_VERSION[benchmark]
    dataset = root / "omnidocbench" / version
    manifest = read_json(dataset / "manifest.json")
    # Fetch verified that v1.5 is a byte-identical image subset of v1.6.
    image_set = dataset.with_name("v1.6") if version == "v1.5" else dataset
    images = [image_set / "images" / name for name in sorted(manifest)]
elif benchmark == "fox":
    images = [image for image, _ in fox_pages(root / benchmark).values()]
else:
    images = [page.image for page in alice_pages(root / benchmark).values()]
if not images:
    sys.exit(f"No benchmark images selected for {benchmark}")

if sample is not None:
    if sample > len(images):
        sys.exit(f"Sample size {sample} exceeds the {len(images)} pages in {benchmark}")
    images = images[:sample]
    run = run.with_name(f"{run.name}.sample{sample}")

if omnidoc:
    image_sha256 = {image.name: manifest[image.name] for image in images}
    for image in images:
        verify_sha256(image, image_sha256[image.name], f"OmniDocBench {version} image {image.name}")
else:
    image_sha256 = {image.name: sha256(image) for image in images}

expected = {
    "benchmark": benchmark,
    "model": model,
    "pack": pack,
    "mode": mode,
    "ocrduet_commit": commit,
    "pack_revision": Path(pack_dir).name,
    "image_sha256": image_sha256,
}
if omnidoc:
    expected.update(engine_commit=engine_commit, code_tree=code_tree, authors_eval=True)
if sample is not None:
    expected["sample"] = sample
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
if [[ "$benchmark" == omnidocbench || "$benchmark" == omnidocbench-v1.0 || "$benchmark" == omnidocbench-v1.5 ]]; then
    "$bin" "$run_dir/images" --model "$model" --model-path "$pack_dir" \
        --mode "$mode" --out-dir "$run_dir" --authors-eval
    python3 -B - "$run_dir" <<'PYSETTINGS'
from pathlib import Path
import sys

from bench.fetch import read_json, write_json

run = Path(sys.argv[1])
metadata = run / "run.json"
record = read_json(metadata)
record["settings"] = read_json(run / "settings.json")
write_json(metadata, record)
PYSETTINGS
else
    "$bin" "$run_dir/images" --model "$model" --model-path "$pack_dir" \
        --mode "$mode" --out-dir "$run_dir"
fi
printf '%s\n' "$run_dir"
