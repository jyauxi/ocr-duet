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
                                   "Fixtures/expected/plain.txt", "", ""])
        self.assertEqual(rows[1][3:5], ["1", "1"])
        self.assertEqual(rows[1][6:], ["Fixtures/python/g.txt", "<|grounding|>x"])

    def test_skipped_lists_name_and_reason(self):
        self.assertEqual(self.run_args("--skipped"), [["waiting", "no expected file yet"]])

    def test_a_name_prints_that_row_even_when_skipped(self):
        self.assertEqual([r[0] for r in self.run_args("waiting")], ["waiting"])
        self.assertEqual(self.run_args("absent"), [])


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
