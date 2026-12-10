#!/usr/bin/env python3
"""Fetch benchmarks into a cache outside the checkout."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

BENCH = Path(__file__).resolve().parent
ALICE_PIN = BENCH / "alice-scan.json"
OMNIDOC_PIN = BENCH / "omnidocbench.json"
OMNIDOC_REPO = "opendatalab/OmniDocBench"
OMNIDOC_DATA = f"https://huggingface.co/datasets/{OMNIDOC_REPO}"
OMNIDOC_TREE = f"https://huggingface.co/api/datasets/{OMNIDOC_REPO}/tree"
OMNIDOC_TOOLKIT = f"https://github.com/{OMNIDOC_REPO}/archive"
FOX_DIR = "focus_benchmark_test"
FOX_ZIP = FOX_DIR + ".zip"
FOX_URL = f"https://huggingface.co/datasets/ucaslcl/Fox_benchmark_data/resolve/main/{FOX_ZIP}"
FOX_SHA256 = "597cd961e2a6ebb85a6356ca522b01992c9c0cf81d2281133baa6eb5db48b8c6"
WIKISOURCE = "https://en.wikisource.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"
ALICE_INDEX = "Index:Lewis Carroll - Alice's Adventures in Wonderland.djvu"
USER_AGENT = "ocr-duet-bench/1.0 (https://github.com/jyauxi/ocr-duet)"


def data_root():
    root = Path(os.environ.get("OCRDUET_BENCH_DIR") or "~/.cache/ocr-duet/bench")
    root = root.expanduser().resolve()
    # Reject other worktrees as well as the checkout containing this script.
    if any((parent / ".git").exists() for parent in (root, *root.parents)):
        raise ValueError("OCRDUET_BENCH_DIR must be outside the repository")
    return root


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def atomic_output(path):
    """Publish only complete files, including after an interrupted download."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            yield output
            output.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path, value):
    with atomic_output(path) as output:
        output.write((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def request(url):
    return urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=60)


def download(url, path):
    with request(url) as source, atomic_output(path) as output:
        shutil.copyfileobj(source, output)


def verify_sha256(path, expected, label):
    actual = sha256(path)
    if actual != expected:
        raise ValueError(f"{label} SHA-256 mismatch: expected {expected}, found {actual}")


def fetch_verified(url, path, expected, label):
    if path.exists():
        verify_sha256(path, expected, label)
        return
    with request(url) as source, atomic_output(path) as output:
        shutil.copyfileobj(source, output)
        output.flush()
        verify_sha256(Path(output.name), expected, label)


def fetch_fox(root):
    root.mkdir(parents=True, exist_ok=True)
    archive = root / FOX_ZIP
    if not archive.exists():
        download(FOX_URL, archive)
    actual = sha256(archive)
    if actual != FOX_SHA256:
        archive.unlink()
        raise ValueError(f"Fox SHA-256 mismatch: expected {FOX_SHA256}, found {actual}")

    target = root / FOX_DIR
    if target.is_dir():
        return
    with ZipFile(archive) as zipped:
        # Extract into an empty staging directory so existing links cannot redirect writes.
        members = []
        for member in zipped.infolist():
            name = PurePosixPath(member.filename)
            if (name.is_absolute() or ".." in name.parts or not name.parts
                    or "\\" in member.filename
                    or stat.S_ISLNK(member.external_attr >> 16)):
                raise ValueError(f"Unsafe Fox ZIP member: {member.filename}")
            members.append(member)
        with tempfile.TemporaryDirectory(dir=root) as staging:
            zipped.extractall(staging, members)
            extracted = Path(staging) / FOX_DIR
            if (not (extracted / "en_page_ocr.json").is_file()
                    or not (extracted / "en_pdf_png").is_dir()):
                raise ValueError("Fox ZIP is missing the English page OCR data")
            extracted.rename(target)


def api(endpoint, **params):
    query = urlencode(dict(action="query", format="json", formatversion=2, **params))
    time.sleep(0.2)
    with request(f"{endpoint}?{query}") as source:
        response = json.load(source)
    if "error" in response:
        raise ValueError(response["error"]["info"])
    return response["query"]["pages"]


def commons_info(file_name, properties, **params):
    page, = api(COMMONS, titles=f"File:{file_name}", redirects=1,
                prop="imageinfo", iiprop=properties, **params)
    if "imageinfo" not in page:
        raise ValueError(f"Commons file is unavailable: {file_name}")
    return page["title"].removeprefix("File:"), page["imageinfo"][0]


def pin_alice(path):
    index, = api(WIKISOURCE, titles=ALICE_INDEX, redirects=1)
    if "missing" in index:
        raise ValueError(f"Wikisource index is unavailable: {ALICE_INDEX}")
    source_name = index["title"].removeprefix("Index:")
    page_prefix = f"Page:{source_name}/"
    file_name, info = commons_info(source_name, "sha1|size")
    count = info["pagecount"]
    pages = {}
    for start in range(1, count + 1, 50):
        titles = "|".join(f"{page_prefix}{num}" for num in range(start, min(start + 50, count + 1)))
        for page in api(WIKISOURCE, titles=titles, prop="proofread|revisions", rvprop="ids"):
            number = int(page["title"].rsplit("/", 1)[1])
            level = 0 if "missing" in page else page["proofread"]["quality"]
            entry = {"level": level}
            if level == 4:
                entry["revid"] = page["revisions"][0]["revid"]
            pages[number] = entry
    if count < 1 or set(pages) != set(range(1, count + 1)):
        raise ValueError(f"Wikisource page inventory does not match the {count}-page scan")
    write_json(path, {"file": file_name, "sha1": info["sha1"], "page_count": count,
                      "pages": {str(num): pages[num] for num in sorted(pages)}})


def verify_scan(pin):
    _, info = commons_info(pin["file"], "sha1")
    if info["sha1"] != pin["sha1"]:
        raise ValueError(f"Alice scan SHA-1 mismatch: expected {pin['sha1']}, found {info['sha1']}")


def page_stem(number):
    return f"page-{int(number):03d}"


def fetch_alice(root, pin):
    verify_scan(pin)
    cache_pin = root / "source.json"
    if cache_pin.exists() and read_json(cache_pin) != pin:
        raise ValueError("The cache holds a different Alice pin. Choose a fresh OCRDUET_BENCH_DIR.")
    write_json(cache_pin, pin)

    manifest = {}
    for number, page in sorted(pin["pages"].items(), key=lambda item: int(item[0])):
        stem = page_stem(number)
        transcript = root / "texts" / f"{stem}.wikitext"
        if page["level"] == 4 and not transcript.exists():
            revision = page["revid"]
            result, = api(WIKISOURCE, revids=revision, prop="revisions",
                          rvprop="ids|content", rvslots="main")
            record, = result["revisions"]
            if record["revid"] != revision:
                raise ValueError(f"Unexpected Wikisource revision for {stem}")
            with atomic_output(transcript) as output:
                output.write(record["slots"]["main"]["content"].encode("utf-8"))

        image = root / "images" / f"{stem}.jpg"
        if not image.exists():
            _, info = commons_info(pin["file"], "url", iiurlwidth=1920,
                                   iiurlparam=f"page{number}-1920px")
            url = info["thumburl"]
            if f"page{number}-" not in urlsplit(url).path.rsplit("/", 1)[-1]:
                raise ValueError(f"Commons returned the wrong page for {stem}")
            time.sleep(0.2)
            download(url, image)
        manifest[image.name] = sha256(image)
    write_json(root / "manifest.json", manifest)


def omnidoc_image_oids(revision):
    tree = f"{OMNIDOC_TREE}/{revision}/images"
    url = f"{tree}?limit=1000"
    visited = set()
    oids = {}
    while url:
        if url in visited or not url.startswith(tree + "?"):
            raise ValueError("Unexpected OmniDocBench image listing pagination URL")
        visited.add(url)
        with request(url) as source:
            for entry in json.load(source):
                if entry["type"] == "file" and entry.get("lfs"):
                    oids[entry["path"]] = entry["lfs"]["oid"]
            next_page = re.search(r'<([^>]+)>;\s*rel="next"', source.headers.get("Link", ""))
        url = next_page[1] if next_page else None
    return oids


def omnidoc_page_names(root, version, pin):
    ground_truth = root / "OmniDocBench.json"
    url = f"{OMNIDOC_DATA}/resolve/{pin['revision']}/{ground_truth.name}"
    fetch_verified(url, ground_truth, pin["ground_truth_sha256"],
                   f"OmniDocBench {version} ground truth")
    pages = read_json(ground_truth)
    if not isinstance(pages, list) or len(pages) != pin["page_count"]:
        raise ValueError(f"OmniDocBench {version} ground truth has an unexpected page count")

    names = set()
    for page in pages:
        name = page["page_info"]["image_path"]
        if not name or "/" in name or "\\" in name or name in (".", "..") or name in names:
            raise ValueError(f"Invalid or duplicate OmniDocBench {version} image name: {name!r}")
        names.add(name)
    return sorted(names)


def fetch_omnidoc_images(dataset, version, revision, names):
    oids = omnidoc_image_oids(revision)
    manifest = {}
    for name in names:
        oid = oids.get(f"images/{name}", "")
        if not re.fullmatch(r"[0-9a-f]{64}", oid):
            raise ValueError(f"Missing OmniDocBench {version} image LFS SHA-256 for {name}")
        manifest[name] = oid
    for name, oid in manifest.items():
        url = f"{OMNIDOC_DATA}/resolve/{revision}/images/{quote(name, safe='')}"
        fetch_verified(url, dataset / "images" / name, oid, f"OmniDocBench {version} image {name}")
    return manifest


def extract_omnidoc_toolkit(archive, target, commit):
    archive_root = f"OmniDocBench-{commit}"
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        for member in members:
            name = PurePosixPath(member.name)
            if (name.is_absolute() or ".." in name.parts or not name.parts
                    or "\\" in member.name or name.parts[0] != archive_root
                    or not (member.isdir() or member.isreg())):
                raise ValueError(f"Unsafe OmniDocBench toolkit tar member: {member.name}")
        # Only create directories and plain files in a fresh staging directory.
        with tempfile.TemporaryDirectory(dir=target.parent) as staging:
            for member in members:
                path = Path(staging) / member.name
                if member.isdir():
                    path.mkdir(parents=True, exist_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(member) as source, path.open("xb") as output:
                        shutil.copyfileobj(source, output)
            extracted = Path(staging) / archive_root
            if not (extracted / "pdf_validation.py").is_file():
                raise ValueError("OmniDocBench toolkit is missing pdf_validation.py")
            extracted.rename(target)


def fetch_omnidoc_toolkit(root, version, pin):
    commit = pin["toolkit_commit"]
    archive = root / "source.tar.gz"
    fetch_verified(f"{OMNIDOC_TOOLKIT}/{commit}.tar.gz", archive, pin["toolkit_sha256"],
                   f"OmniDocBench {version} toolkit")
    source = root / "source"
    venv = root / "venv"
    installed = venv / "source.json"
    with (root / ".install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not source.is_dir():
            extract_omnidoc_toolkit(archive, source, commit)
        python = venv / "bin" / "python"
        if installed.exists() and read_json(installed) == commit and python.is_file():
            return
        subprocess.run(["python3.10", "-m", "venv", str(venv)], check=True)
        requirements = ["."] if version == "v1.6" else ["-r", "requirements.txt"]
        subprocess.run([str(python), "-m", "pip", "install", *requirements],
                       cwd=source, check=True)
        write_json(installed, commit)


def fetch_omnidocbench(root, pins):
    v16_images = {}
    for version in ("v1.6", "v1.5", "v1.0"):
        pin = pins[version]
        dataset = root / version
        names = omnidoc_page_names(dataset, version, pin)
        if version == "v1.5":
            missing = set(names) - v16_images.keys()
            if missing:
                raise ValueError(f"OmniDocBench v1.5 image missing from v1.6: {min(missing)}")
            manifest = {name: v16_images[name] for name in names}
        else:
            manifest = fetch_omnidoc_images(dataset, version, pin["revision"], names)
            if version == "v1.6":
                v16_images = manifest
        write_json(dataset / "manifest.json", manifest)

    for version, pin in pins.items():
        fetch_omnidoc_toolkit(root / "toolkit" / version, version, pin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("fox", "alice-scan", "pin-alice", "omnidocbench"))
    args = parser.parse_args()
    try:
        if args.command == "pin-alice":
            pin_alice(ALICE_PIN)
        elif args.command == "fox":
            fetch_fox(data_root() / "fox")
        elif args.command == "omnidocbench":
            fetch_omnidocbench(data_root() / "omnidocbench", read_json(OMNIDOC_PIN))
        else:
            fetch_alice(data_root() / "alice-scan", read_json(ALICE_PIN))
    except (OSError, ValueError, KeyError, BadZipFile, tarfile.TarError,
            subprocess.CalledProcessError) as error:
        parser.exit(1, f"fetch: {error}\n")


if __name__ == "__main__":
    main()
