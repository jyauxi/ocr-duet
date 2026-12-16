import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


class RunScriptTests(unittest.TestCase):
    def test_sample_is_refused_for_fox_and_alice(self):
        for benchmark in ("fox", "alice-scan"):
            with self.subTest(benchmark=benchmark):
                completed = subprocess.run(
                    ["bash", "bench/run.sh", benchmark, "deepseek", "org/pack", "gundam",
                     "--sample", "2"],
                    cwd=REPO, capture_output=True, text=True)
                self.assertEqual(completed.returncode, 2)
                self.assertIn("Usage:", completed.stdout)

    def test_executable_checksum_refused_before_model_lookup(self):
        for benchmark, model in (("mpdocbench", "unlimited"),
                                 ("mpdocbench", "deepseek-ocr-2"),
                                 ("mpdocbench", "unlimited-ocr-2"),
                                 ("omnidocbench-v1.5", "deepseek-ocr-2"),
                                 ("omnidocbench", "unlimited-ocr-2")):
            with self.subTest(benchmark=benchmark, model=model):
                completed = subprocess.run(
                    ["bash", "bench/run.sh", benchmark, model, "org/pack", "gundam",
                     "--executable", "/bin/sh", "--executable-sha256", "0" * 64],
                    cwd=REPO, capture_output=True, text=True)
                self.assertNotEqual(completed.returncode, 0)
                self.assertIn("SHA-256 mismatch", completed.stderr)

    def test_document_publish_and_resume(self):
        import json
        import os
        from tempfile import TemporaryDirectory
        from bench.fetch import MPDOC_PIN, mpdoc_source, read_json, sha256

        with TemporaryDirectory() as directory:
            root = Path(directory)
            bench = root / "bench"
            dataset = bench / "mpdocbench"
            source = mpdoc_source(dataset, read_json(MPDOC_PIN))
            source.mkdir(parents=True)
            images = dataset / "images/fake"
            images.mkdir(parents=True)
            for number in (1, 2, 10):
                (images / f"page_{number}.jpg").write_text(str(number))
            (source / "MPDocBench.json").write_text(json.dumps([{"page_info": {
                "image_path": "fake.pdf",
                "images_list": ["images/fake/page_10.jpg", "images/fake/page_1.jpg",
                                "images/fake/page_2.jpg"]}}]))
            pack = root / "hub/models--org--pack/snapshots/revision"
            pack.mkdir(parents=True)
            executable = root / "ocrduet"
            executable.write_text("""#!/usr/bin/env python3
import os, pathlib, sys
print(" ".join(p.read_text() for p in sorted(pathlib.Path(sys.argv[1]).iterdir())))
if os.environ.get("FAIL_OCR"):
    sys.exit(1)
pathlib.Path(sys.argv[sys.argv.index("--stats-file") + 1]).write_text(
    '{"chunks": [{"generated_tokens": 1, "token_cap": 32768}]}')
""")
            executable.chmod(0o755)
            checksum = sha256(executable)
            command = ["bash", "bench/run.sh", "mpdocbench", "unlimited", "org/pack", "gundam",
                       "--executable", str(executable), "--executable-sha256", checksum,
                       "--engine-commit", "a" * 40]
            env = {**os.environ, "OCRDUET_BENCH_DIR": str(bench), "HF_HUB_CACHE": str(root / "hub")}

            def run(**settings):
                return subprocess.run(command, cwd=REPO, capture_output=True, text=True,
                                      env={**env, **settings})

            failed = run(FAIL_OCR="1")
            self.assertNotEqual(failed.returncode, 0)
            dirs = list((bench / "runs").glob(f"*.{checksum[:8]}"))
            self.assertEqual(len(dirs), 1, failed.stderr)
            output = dirs[0] / "fake.md"
            self.assertFalse(output.exists())
            complete = run()
            self.assertEqual(complete.returncode, 0, complete.stderr)
            self.assertEqual(output.read_text().strip(), "1 2 10")
            self.assertEqual(run(FAIL_OCR="1").returncode, 0)
            (images / "page_2.jpg").write_text("changed")
            refused = run()
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("Run inputs differ", refused.stderr)
