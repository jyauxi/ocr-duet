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
