#!/usr/bin/python3
"""Print one fixture per line from Fixtures/MANIFEST.json as tab-separated fields:
name, expected, python, pack_path, then one field per ocrduet argument.
A row's optional "follow_up" image becomes --follow-up <path>.
pack_path is empty unless the row names a "pack" ("org/name@revision"): then it is that
revision's snapshot in the Hugging Face cache ($HF_HOME/hub, default ~/.cache/huggingface),
or "MISSING:<pack>" when the snapshot is not there, so the gate can name what to download.
Shared by gate.sh and bless.sh so both read the same manifest the same way.
A row with a "skip" reason is left out of the full list; `--skipped` prints those rows
instead, as name and reason. Optional argument: a fixture name to print only that one,
skipped or not (bless.sh blesses a skipped row before its skip is removed)."""
import json, os, sys
from pathlib import Path


def pack_path(pack):
    if not pack:
        return ""
    repo, _, revision = pack.partition("@")
    default_home = Path.home() / ".cache" / "huggingface"
    hf_home = Path(os.environ.get("HF_HOME") or default_home).expanduser()
    hub = Path(os.environ.get("HF_HUB_CACHE") or hf_home / "hub").expanduser()
    snapshot = hub / ("models--" + repo.replace("/", "--")) / "snapshots" / revision
    return str(snapshot) if revision and (snapshot / "config.json").is_file() else "MISSING:" + pack


m = json.load(open("Fixtures/MANIFEST.json"))
arg = sys.argv[1] if len(sys.argv) > 1 else None
for f in m["fixtures"]:
    if arg == "--skipped":
        if f.get("skip"):
            print("\t".join([f["name"], f["skip"]]))
        continue
    if arg and f["name"] != arg:
        continue
    if not arg and f.get("skip"):
        continue
    pack = pack_path(f.get("pack"))
    args = [f["input"], "--model", f["model"]]
    if f["fused"]:
        args.append("--fused")
    if f["require_detections"]:
        args.append("--require-detections")
    if f["prompt"]:
        args.extend(["--prompt", f["prompt"]])
    if pack and not pack.startswith("MISSING:"):
        args.extend(["--model-path", pack])
    if f.get("follow_up"):
        args.extend(["--follow-up", f["follow_up"]])
    print("\t".join([f["name"], f["expected"], f["python"] or "", pack, *args]))
