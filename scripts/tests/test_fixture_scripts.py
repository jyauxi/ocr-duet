"""Tests of the gate's helper scripts: python3 -m unittest discover scripts/tests"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
ROW = {"input": "Fixtures/a.pdf", "model": "unlimited", "fused": False,
       "require_detections": False, "python": None, "prompt": None}


class FixtureArgs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "Fixtures").mkdir()
        rows = [
            {**ROW, "name": "plain", "expected": "Fixtures/expected/plain.txt"},
            {**ROW, "name": "grounded", "model": "deepseek", "require_detections": True,
             "prompt": "<|grounding|>x", "python": "Fixtures/python/g.txt", "fused": True,
             "expected": "Fixtures/expected/g.txt"},
            {**ROW, "name": "waiting", "expected": "Fixtures/expected/w.txt",
             "skip": "no expected file yet"},
        ]
        (root / "Fixtures" / "MANIFEST.json").write_text(json.dumps({"fixtures": rows}))
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def run_args(self, *args):
        out = subprocess.run(["/usr/bin/python3", str(SCRIPTS / "fixture-args.py"), *args],
                             cwd=self.root, check=True, capture_output=True, text=True).stdout
        return [line.split("\t") for line in out.splitlines()]

    def test_full_list_has_every_row_but_the_skipped_one(self):
        rows = self.run_args()
        self.assertEqual([r[0] for r in rows], ["plain", "grounded"])
        self.assertEqual(rows[0], ["plain", "Fixtures/a.pdf", "unlimited", "0", "0",
                                   "Fixtures/expected/plain.txt", "", "", ""])
        self.assertEqual(rows[1][3:5], ["1", "1"])
        self.assertEqual(rows[1][6:], ["Fixtures/python/g.txt", "<|grounding|>x", ""])

    def test_skipped_lists_name_and_reason(self):
        self.assertEqual(self.run_args("--skipped"), [["waiting", "no expected file yet"]])

    def test_a_name_prints_that_row_even_when_skipped(self):
        self.assertEqual([r[0] for r in self.run_args("waiting")], ["waiting"])
        self.assertEqual(self.run_args("absent"), [])


class FixturePack(unittest.TestCase):
    """A row's "pack" resolves to that revision's snapshot in the Hub cache."""

    def run_with(self, pack, cached):
        with tempfile.TemporaryDirectory() as t:
            root, hf = Path(t, "repo"), Path(t, "hf")
            (root / "Fixtures").mkdir(parents=True)
            row = {**ROW, "name": "pinned", "expected": "e.txt", "pack": pack}
            (root / "Fixtures" / "MANIFEST.json").write_text(json.dumps({"fixtures": [row]}))
            snapshot = hf / "hub" / "models--org--pack" / "snapshots" / "abc123"
            if cached:
                snapshot.mkdir(parents=True)
                (snapshot / "config.json").write_text("{}")
            out = subprocess.run(["/usr/bin/python3", str(SCRIPTS / "fixture-args.py")],
                                 cwd=root, env={"HF_HOME": str(hf)}, check=True,
                                 capture_output=True, text=True).stdout
            return out.rstrip("\n").split("\t")[8], str(snapshot)

    def test_a_cached_pack_resolves_to_its_snapshot(self):
        path, snapshot = self.run_with("org/pack@abc123", cached=True)
        self.assertEqual(path, snapshot)

    def test_an_uncached_pack_is_named_as_missing(self):
        path, _ = self.run_with("org/pack@abc123", cached=False)
        self.assertEqual(path, "MISSING:org/pack@abc123")


class ShellRead(unittest.TestCase):
    """gate.sh and bless.sh read rows on 0x1F: a row without a python reference must
    not shift its prompt and pack into the wrong fields, as a tab read does."""

    READ = ('{ IFS=$%s read -r name input model fused detect expected python prompt pack; '
            'printf "%%s|%%s|%%s" "$python" "$prompt" "$pack"; }')

    def read_row(self, separator):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / "Fixtures").mkdir()
            row = {**ROW, "name": "r", "expected": "e.txt", "prompt": "Multi page parsing."}
            (root / "Fixtures" / "MANIFEST.json").write_text(json.dumps({"fixtures": [row]}))
            translate = "| tr '\\t' '\\037' " if separator == "'\\037'" else ""
            script = (f"/usr/bin/python3 {SCRIPTS / 'fixture-args.py'} {translate}| "
                      + self.READ % separator)
            return subprocess.run(["bash", "-c", script], cwd=root, check=True,
                                  capture_output=True, text=True).stdout

    def test_reading_on_0x1f_keeps_empty_fields(self):
        self.assertEqual(self.read_row("'\\037'"), "|Multi page parsing.|")

    def test_reading_on_tab_shifts_fields(self):
        self.assertNotEqual(self.read_row("'\\t'"), "|Multi page parsing.|")


class Parity(unittest.TestCase):
    def test_counts_differing_lines_ignoring_trailing_newlines(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = Path(t, "a"), Path(t, "b")
            a.write_text("one\ntwo\nthree\n\n\n")
            b.write_text("one\nTWO\nthree")
            out = subprocess.run(["/usr/bin/python3", str(SCRIPTS / "parity.py"), str(a),
                                  str(b)], check=True, capture_output=True, text=True).stdout
            self.assertEqual(out.strip(), "2")
            b.write_text("one\ntwo\nthree\n")
            out = subprocess.run(["/usr/bin/python3", str(SCRIPTS / "parity.py"), str(a),
                                  str(b)], check=True, capture_output=True, text=True).stdout
            self.assertEqual(out.strip(), "0")


if __name__ == "__main__":
    unittest.main()
