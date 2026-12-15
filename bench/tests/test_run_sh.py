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
