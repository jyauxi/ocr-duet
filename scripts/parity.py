#!/usr/bin/python3
"""Line distance between a live Swift output and its Python reference:
`diff | grep -c '^[<>]'` after stripping trailing newlines. Prints the count."""
import subprocess, sys, tempfile
def norm(p): return open(p, encoding="utf-8").read().rstrip("\n") + "\n"
a, b = sys.argv[1], sys.argv[2]
with tempfile.NamedTemporaryFile("w", suffix=".a", delete=False) as fa, tempfile.NamedTemporaryFile("w", suffix=".b", delete=False) as fb:
    fa.write(norm(a)); fb.write(norm(b))
out = subprocess.run(["diff", fa.name, fb.name], capture_output=True, text=True).stdout
print(sum(1 for line in out.splitlines() if line[:1] in "<>"))
