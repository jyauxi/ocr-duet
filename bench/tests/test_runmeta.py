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
                "settings": settings, "engine_commit": "engine", "code_tree": "tree",
            }
            self.assertTrue(same_run_inputs(previous, previous))
            for field, changed_value in changes.items():
                with self.subTest(benchmark=benchmark, field=field):
                    expected = {**previous, "settings": {**settings, field: changed_value}}
                    self.assertFalse(same_run_inputs(previous, expected))

    def test_omnidocbench_resume_requires_matching_engine_commit(self):
        for benchmark in ("omnidocbench", "omnidocbench-v1.0"):
            with self.subTest(benchmark=benchmark):
                incomplete = {**self.previous, "benchmark": benchmark, "code_tree": "tree"}
                previous = {**incomplete, "engine_commit": "old-engine"}
                expected = {**previous, "engine_commit": "new-engine"}
                self.assertFalse(same_run_inputs(previous, expected))
                self.assertFalse(same_run_inputs(previous, incomplete))
                self.assertFalse(same_run_inputs(incomplete, previous))
                self.assertFalse(same_run_inputs(incomplete, incomplete))

    def test_omnidocbench_resume_accepts_unknown_settings_at_launch(self):
        for benchmark in ("omnidocbench", "omnidocbench-v1.0"):
            with self.subTest(benchmark=benchmark):
                expected = {**self.previous, "benchmark": benchmark, "engine_commit": "engine", "code_tree": "tree"}
                previous = {**expected, "settings": {"totalLength": 8192}}
                self.assertTrue(same_run_inputs(previous, expected))
                self.assertTrue(same_run_inputs(expected, expected))
                self.assertFalse(same_run_inputs(expected, previous))

    def test_resume_compares_sample(self):
        for benchmark in ("fox", "alice-scan", "omnidocbench", "omnidocbench-v1.0"):
            with self.subTest(benchmark=benchmark):
                full = {**self.previous, "benchmark": benchmark, "engine_commit": "engine", "code_tree": "tree"}
                sample = {**full, "sample": 5}
                self.assertTrue(same_run_inputs(sample, sample))
                self.assertFalse(same_run_inputs(full, sample))
                self.assertFalse(same_run_inputs(sample, full))
                self.assertFalse(same_run_inputs(sample, {**sample, "sample": 6}))

    def test_omnidocbench_resume_requires_matching_code_tree(self):
        for benchmark in ("omnidocbench", "omnidocbench-v1.0"):
            with self.subTest(benchmark=benchmark):
                previous = {**self.previous, "benchmark": benchmark,
                            "engine_commit": "engine", "code_tree": "old-tree"}
                self.assertTrue(same_run_inputs(previous, dict(previous)))
                self.assertFalse(same_run_inputs(previous, {**previous, "code_tree": "new-tree"}))
                missing = {key: value for key, value in previous.items() if key != "code_tree"}
                self.assertFalse(same_run_inputs(missing, previous))

    def test_stage_one_resume_ignores_engine_commit(self):
        for benchmark in ("fox", "alice-scan"):
            with self.subTest(benchmark=benchmark):
                previous = {**self.previous, "benchmark": benchmark, "engine_commit": "old-engine"}
                expected = {**previous, "engine_commit": "new-engine"}
                self.assertTrue(same_run_inputs(previous, expected))

    def test_executable_hash_is_part_of_resume_and_directory(self):
        from bench.runmeta import run_name

        previous = {**self.previous, "executable_sha256": "a" * 64}
        self.assertFalse(same_run_inputs(previous, {**previous, "executable_sha256": "b" * 64}))
        self.assertTrue(run_name(previous).endswith(".aaaaaaaa"))

    def test_same_omnidoc_executable_can_resume_from_a_saved_binary(self):
        previous = {**self.previous, "benchmark": "omnidocbench",
                    "executable_sha256": "a" * 64, "engine_commit": "engine", "code_tree": "tree"}
        supplied = {key: value for key, value in previous.items() if key != "code_tree"}
        self.assertTrue(same_run_inputs(previous, supplied))
