import unittest

from bench.runmeta import same_run_inputs


class RunMetadataTests(unittest.TestCase):
    def setUp(self):
        self.previous = {
            "benchmark": "fox",
            "model": "deepseek",
            "pack": "mlx-community/DeepSeek-OCR-4bit",
            "mode": "gundam",
            "ocrduet_commit": "old-commit",
            "pack_revision": "cached-revision",
            "image_sha256": {"page.jpg": "image-hash"},
        }

    def test_resume_accepts_different_ocrduet_commit(self):
        expected = {**self.previous, "ocrduet_commit": "new-commit"}
        self.assertTrue(same_run_inputs(self.previous, expected))

    def test_resume_refuses_different_pack_revision(self):
        expected = {**self.previous, "pack_revision": "new-revision"}
        self.assertFalse(same_run_inputs(self.previous, expected))

    def test_omnidocbench_resume_compares_all_resolved_settings(self):
        settings = {
            "prompt": "<|grounding|>Convert the document to markdown.",
            "ngramSize": 40,
            "windowSize": 90,
            "exemptTokenIDs": [101, 102],
            "totalLength": 8192,
            "tileCap": 6,
        }
        changes = {
            "prompt": "different prompt",
            "ngramSize": 39,
            "windowSize": 91,
            "exemptTokenIDs": [101, 103],
            "totalLength": 8000,
            "tileCap": 9,
        }
        for benchmark in ("omnidocbench", "omnidocbench-v1.0"):
            previous = {
                **self.previous, "benchmark": benchmark,
                "settings": settings, "engine_commit": "engine",
            }
            self.assertTrue(same_run_inputs(previous, previous))
            for field, changed_value in changes.items():
                with self.subTest(benchmark=benchmark, field=field):
                    expected = {**previous, "settings": {**settings, field: changed_value}}
                    self.assertFalse(same_run_inputs(previous, expected))

    def test_omnidocbench_resume_requires_matching_engine_and_settings(self):
        for benchmark in ("omnidocbench", "omnidocbench-v1.0"):
            with self.subTest(benchmark=benchmark):
                previous = {
                    **self.previous, "benchmark": benchmark,
                    "settings": {"totalLength": 8192}, "engine_commit": "old-engine",
                }
                self.assertFalse(same_run_inputs(previous, {**previous, "engine_commit": "new-engine"}))
                for field in ("settings", "engine_commit"):
                    incomplete = {key: value for key, value in previous.items() if key != field}
                    self.assertFalse(same_run_inputs(incomplete, previous))
                    self.assertFalse(same_run_inputs(incomplete, incomplete))

    def test_stage_one_resume_ignores_engine_commit(self):
        for benchmark in ("fox", "alice-scan"):
            with self.subTest(benchmark=benchmark):
                previous = {**self.previous, "benchmark": benchmark, "engine_commit": "old-engine"}
                expected = {**previous, "engine_commit": "new-engine"}
                self.assertTrue(same_run_inputs(previous, expected))
