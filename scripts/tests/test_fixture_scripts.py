"""Tests of the gate's helper scripts: python3 -m unittest discover scripts/tests"""
import json
import os
import shutil
import sys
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
        self.assertEqual(rows[0], ["plain", "Fixtures/expected/plain.txt", "", "",
                                   "Fixtures/a.pdf", "--model", "unlimited"])
        self.assertEqual(rows[1], ["grounded", "Fixtures/expected/g.txt", "Fixtures/python/g.txt",
                                   "", "Fixtures/a.pdf", "--model", "deepseek", "--fused",
                                   "--require-detections", "--prompt", "<|grounding|>x"])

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
            return out.rstrip("\n").split("\t")[3], str(snapshot)

    def test_a_cached_pack_resolves_to_its_snapshot(self):
        path, snapshot = self.run_with("org/pack@abc123", cached=True)
        self.assertEqual(path, snapshot)

    def test_an_uncached_pack_is_named_as_missing(self):
        path, _ = self.run_with("org/pack@abc123", cached=False)
        self.assertEqual(path, "MISSING:org/pack@abc123")


class ShellRead(unittest.TestCase):
    """gate.sh and bless.sh read rows on 0x1F: a row without a python reference must
    not shift its pack and arguments into the wrong fields, as a tab read does."""

    READ = ('{ IFS=$%s read -r -a row; '
            'printf "%%s|%%s|%%s" "${row[2]}" "${row[3]}" "${row[8]}"; }')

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
        self.assertEqual(self.read_row("'\\037'"), "||Multi page parsing.")

    def test_reading_on_tab_shifts_fields(self):
        self.assertNotEqual(self.read_row("'\\t'"), "||Multi page parsing.")


class FollowUpFixture(unittest.TestCase):
    def test_gate_and_bless_forward_fixture_arguments(self):
        # Exercise copies of the wrappers with a fake compiler and CLI, in a synthetic repo.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "Fixtures").mkdir()
            (root / "scripts").mkdir()
            (root / ".build/release").mkdir(parents=True)
            (root / "bin").mkdir()
            row = {**ROW, "name": "chat", "input": "first page.png",
                   "follow_up": "second page.png", "prompt": "Free OCR. *",
                   "require_detections": True, "expected": "Fixtures/chat.txt"}
            (root / "Fixtures/MANIFEST.json").write_text(
                json.dumps({"engine": "test", "fixtures": [row]}))
            for name in ("fixture-args.py", "gate.sh", "bless.sh"):
                shutil.copy(SCRIPTS / name, root / "scripts" / name)
            swift = root / "bin/swift"
            swift.write_text("#!/bin/sh\nexit 0\n")
            swift.chmod(0o755)
            cli = root / ".build/release/ocrduet"
            cli.write_text(f"#!{sys.executable}\n"
                           "import json, sys\n"
                           "with open('argv.json', 'w') as f: json.dump(sys.argv[1:], f)\n"
                           "print('synthetic output')\n")
            cli.chmod(0o755)
            env = {**os.environ, "PATH": f"{root / 'bin'}:{os.environ['PATH']}"}
            fields = subprocess.check_output(
                ["/usr/bin/python3", "scripts/fixture-args.py"], cwd=root, text=True
            ).rstrip("\n").split("\t")
            args = fields[4:]
            self.assertEqual(args, ["first page.png", "--model", "unlimited",
                                    "--require-detections", "--prompt", "Free OCR. *",
                                    "--follow-up", "second page.png"])
            for script, options, extra in (
                ("gate.sh", [], ["--check", "--expected", row["expected"]]),
                ("bless.sh", ["chat"], []),
            ):
                with self.subTest(script=script):
                    subprocess.run(["/bin/bash", f"scripts/{script}", *options], cwd=root,
                                   env=env, check=True, capture_output=True, text=True)
                    self.assertEqual(json.loads((root / "argv.json").read_text()), args + extra)


class FollowUpCLI(unittest.TestCase):
    def test_refuses_incompatible_inputs_before_loading_model(self):
        root = SCRIPTS.parent
        cli = root / ".build/debug/ocrduet"
        if not cli.is_file():
            self.skipTest("debug ocrduet is not built")
        first = "Fixtures/gold/invoice-acme.png"
        second = "Fixtures/gold/table-quarterly.png"
        cases = [
            (first, ["--fused"], "--fused"),
            (first, ["--authors-eval"], "--authors-eval"),
            (first, ["--out-dir", "unused"], "--out-dir"),
            (first, ["--text-file", "unused"], "--text-file"),
            (first, ["--count-tokens", "unused"], "--count-tokens"),
            ("Fixtures/multipage.pdf", [], "single page"),
            ("Fixtures/gold/multipage-demo", [], "single page"),
        ]
        for document, options, reason in cases:
            with self.subTest(document=document, options=options):
                result = subprocess.run(
                    [str(cli), document, "--follow-up", second, "--model", "deepseek-ocr-2",
                     "--model-path", "missing-test-pack", *options],
                    cwd=root, capture_output=True, text=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                diagnostic = result.stderr.partition("\n")[0]
                self.assertIn("--follow-up", diagnostic)
                self.assertIn(reason, diagnostic)
                self.assertNotIn("missing-test-pack", diagnostic)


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
