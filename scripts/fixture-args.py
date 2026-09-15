#!/usr/bin/python3
"""Print one fixture per line from Fixtures/MANIFEST.json as tab-separated fields:
name, input, model, fused(0/1), require_detections(0/1), expected, python, prompt.
Shared by gate.sh and bless.sh so both read the same manifest the same way.
Optional argument: a fixture name to print only that one."""
import json, sys
m = json.load(open("Fixtures/MANIFEST.json"))
want = sys.argv[1] if len(sys.argv) > 1 else None
for f in m["fixtures"]:
    if want and f["name"] != want:
        continue
    print("\t".join([f["name"], f["input"], f["model"], "1" if f["fused"] else "0",
                     "1" if f["require_detections"] else "0", f["expected"], f["python"] or "",
                     f["prompt"] or ""]))
