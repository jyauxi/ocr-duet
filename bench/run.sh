#!/usr/bin/env bash
# Run from any directory. Fetch the benchmark first with bench/fetch.py.
# For Fox, run bench/run.sh fox-counts before scoring; it needs the cached DeepSeek-OCR-4bit pack.
# After OCR completes, run python3 bench/score.py <benchmark> <run dir>.
set -euo pipefail

invocation_dir="$PWD"
cd "$(dirname "$0")/.."

usage() {
    echo "Usage: bench/run.sh <fox|alice-scan|omnidocbench|omnidocbench-v1.0|omnidocbench-v1.5|mpdocbench> <deepseek|unlimited|deepseek-ocr-2|unlimited-ocr-2> <org/pack> <gundam|base> [--sample <n>] [--executable <path> --executable-sha256 <hex> --engine-commit <sha>]"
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

[[ $# -ge 4 ]] || usage
benchmark="$1"
model="$2"
pack="$3"
mode="$4"
shift 4
sample=""
executable=""
checksum=""
engine=""
while [[ $# -gt 0 ]]; do
    [[ $# -ge 2 && -n "$2" ]] || usage
    case "$1" in
        --sample) [[ -z "$sample" && "$2" =~ ^[1-9][0-9]*$ ]] || usage; sample="$2" ;;
        --executable) [[ -z "$executable" ]] || usage; executable="$2" ;;
        --executable-sha256) [[ -z "$checksum" && "$2" =~ ^[0-9a-fA-F]{64}$ ]] || usage; checksum="$2" ;;
        --engine-commit) [[ -z "$engine" && "$2" =~ ^[0-9a-f]{40}$ ]] || usage; engine="$2" ;;
        *) usage ;;
    esac
    shift 2
done

[[ -z "$sample" || "$benchmark" == omnidocbench || "$benchmark" == omnidocbench-v1.0 || "$benchmark" == omnidocbench-v1.5 ]] || usage
case "$benchmark" in fox|alice-scan|omnidocbench|omnidocbench-v1.0|omnidocbench-v1.5|mpdocbench) ;; *) usage ;; esac
case "$model" in deepseek|unlimited|deepseek-ocr-2|unlimited-ocr-2) ;; *) usage ;; esac
case "$benchmark:$model:$mode" in fox:*-ocr-2:*|alice-scan:*-ocr-2:*|mpdocbench:deepseek-ocr-2:base) usage ;; esac
case "$mode" in gundam|base) ;; *) usage ;; esac
[[ "$pack" =~ ^[a-zA-Z0-9_-]+/[a-zA-Z0-9_-][a-zA-Z0-9._-]*$ ]] || usage

if [[ -n "$executable" ]]; then
    [[ -n "$checksum" ]] || usage
    [[ "$executable" == /* ]] || executable="$invocation_dir/$executable"
    bin="$executable"
    engine="$(python3 -B - "$bin" "$checksum" "$engine" <<'PYBIN'
import os
from pathlib import Path
import re
import sys

from bench.fetch import read_json, verify_sha256

path, checksum, engine = sys.argv[1:]
try:
    binary = Path(path)
    verify_sha256(binary, checksum.lower(), "ocrduet executable")
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError(f"Not an executable file: {binary}")
    if not engine:
        sidecar = binary.with_name(binary.name + ".json")
        provenance = read_json(sidecar) if sidecar.is_file() else {}
        if provenance.get("executable_sha256") == checksum.lower():
            engine = provenance.get("engine_commit", "")
    if not isinstance(engine, str) or not re.fullmatch(r"[0-9a-f]{40}", engine):
        raise ValueError("Supply --engine-commit or a checksum-matched executable provenance JSON.")
except (OSError, ValueError) as error:
    sys.exit(str(error))
print(engine)
PYBIN
)"
    checksum="$(printf '%s' "$checksum" | tr '[:upper:]' '[:lower:]')"
else
    [[ -z "$checksum" && -z "$engine" ]] || usage
fi

pack_dir="$(snapshot "$pack")"
commit="$(git rev-parse HEAD)"
if [[ -z "$executable" ]]; then
    build_cli
    checksum="$(python3 -B -c 'from bench.fetch import sha256; from pathlib import Path; import sys; print(sha256(Path(sys.argv[1])))' "$bin")"
fi
run_dir="$(python3 -B - "$benchmark" "$model" "$pack" "$mode" "$commit" "$pack_dir" "$sample" "$checksum" "$engine" <<'PY'
from datetime import datetime, timezone
import fcntl
from pathlib import Path
import subprocess
import sys

from bench.fetch import (MPDOC_PIN, data_root, mpdoc_documents, mpdoc_source, read_json,
                         sha256, verify_sha256, write_json)
from bench.runmeta import OMNIDOCBENCH_GENERATION_VERSION, OMNIDOCBENCH_NAMES, run_name, same_run_inputs
from bench.runmpdoc import settings_for
from bench.score import alice_pages, fox_pages

benchmark, model, pack, mode, commit, pack_dir, sample_arg, checksum, engine_commit = sys.argv[1:]
sample = int(sample_arg) if sample_arg else None
root = data_root()
external = bool(engine_commit)
if not external:
    pins = read_json(Path("Package.resolved"))["pins"]
    engine_commit = next(pin["state"]["revision"] for pin in pins
                         if pin["identity"] == "mlx-swift-lm")
omnidoc = benchmark in OMNIDOCBENCH_NAMES
if omnidoc and not external:
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all", "--",
         "Sources/", "Package.swift", "Package.resolved"],
        text=True,
    )
    if dirty:
        sys.exit(f"OmniDocBench requires clean Sources/, Package.swift and Package.resolved:\n{dirty}")
    code_tree = " ".join(subprocess.check_output(
        ["git", "rev-parse", "HEAD:Sources", "HEAD:Package.swift", "HEAD:Package.resolved"],
        text=True,
    ).split())
if omnidoc:
    version = OMNIDOCBENCH_GENERATION_VERSION[benchmark]
    dataset = root / "omnidocbench" / version
    manifest = read_json(dataset / "manifest.json")
    # Fetch verified that v1.5 is a byte-identical image subset of v1.6.
    image_set = dataset.with_name("v1.6") if version == "v1.5" else dataset
    images = [image_set / "images" / name for name in sorted(manifest)]
elif benchmark == "mpdocbench":
    dataset = root / benchmark
    pin = read_json(MPDOC_PIN)
    documents = mpdoc_documents(dataset, mpdoc_source(dataset, pin))
    images = [page for _, pages in documents.values() for page in pages]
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

if omnidoc:
    image_sha256 = {image.name: manifest[image.name] for image in images}
    for image in images:
        verify_sha256(image, image_sha256[image.name], f"OmniDocBench {version} image {image.name}")
elif benchmark == "mpdocbench":
    image_sha256 = {str(image.relative_to(dataset / "images")): sha256(image) for image in images}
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
    "executable_sha256": checksum,
    "engine_commit": engine_commit,
}
if omnidoc:
    expected["authors_eval"] = True
    if not external:
        expected["code_tree"] = code_tree
elif benchmark == "mpdocbench":
    expected["settings"] = settings_for(model, mode)
if sample is not None:
    expected["sample"] = sample
run = root / "runs" / run_name(expected)
run.mkdir(parents=True, exist_ok=True)
metadata = run / "run.json"
with (run / ".metadata.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    if metadata.exists():
        if not same_run_inputs(read_json(metadata), expected):
            sys.exit(f"Run inputs differ from {metadata}. Move the old run before starting another.")
    else:
        if any(run.rglob("*.md")):
            sys.exit(f"Existing OCR output has no run.json in {run}")
        write_json(metadata, {**expected, "date": datetime.now(timezone.utc).isoformat()})

if benchmark == "mpdocbench":
    print(run)
    sys.exit(0)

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

if [[ "$benchmark" == mpdocbench ]]; then
    python3 -B - "$run_dir" "$bin" "$model" "$pack_dir" "$mode" <<'PYMPDOC'
from pathlib import Path
import subprocess
import sys

from bench.fetch import MPDOC_PIN, data_root, mpdoc_documents, mpdoc_source, read_json
from bench.runmpdoc import run_documents

run, binary, model, pack_dir, mode = sys.argv[1:]
root = data_root() / "mpdocbench"
pin = read_json(MPDOC_PIN)
try:
    documents = mpdoc_documents(root, mpdoc_source(root, pin))
    run_documents(Path(run), documents, binary, model, pack_dir, mode)
except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
    sys.exit(f"MPDocBench: {error}")
PYMPDOC
elif [[ "$benchmark" == omnidocbench || "$benchmark" == omnidocbench-v1.0 || "$benchmark" == omnidocbench-v1.5 ]]; then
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
