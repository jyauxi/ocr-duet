import hashlib
from io import StringIO
from pathlib import Path
import tempfile
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from bench import fetch, score


class MPDocBenchTests(unittest.TestCase):
    def test_zip_reuses_pinned_bytes_and_refuses_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pages.zip"
            path.write_bytes(b"good")
            pin = {"url": "unused", "size": 4, "sha256": hashlib.sha256(b"good").hexdigest()}
            with patch.object(fetch, "request") as request:
                fetch.fetch_mpdoc_zip(path, pin)
                path.write_bytes(b"evil")
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    fetch.fetch_mpdoc_zip(path, pin)
                request.assert_not_called()

    def test_slidevqa_without_credentials(self):
        hub = ModuleType("huggingface_hub")
        hub.get_token = lambda: None
        hub.hf_hub_download = Mock()
        errors = ModuleType("huggingface_hub.errors")
        errors.HfHubHTTPError = RuntimeError
        arrow = ModuleType("pyarrow")
        arrow.parquet = ModuleType("pyarrow.parquet")
        pillow = ModuleType("PIL")
        pillow.Image = Mock()
        modules = {"huggingface_hub": hub, "huggingface_hub.errors": errors,
                   "pyarrow": arrow, "pyarrow.parquet": arrow.parquet, "PIL": pillow}
        with patch.dict("sys.modules", modules), patch("sys.stderr", new_callable=StringIO) as log:
            self.assertFalse(fetch.fetch_slidevqa(Path("."), {}))
            self.assertIn("skipping 11 documents", log.getvalue())
            self.assertIn("sign in to Hugging Face", log.getvalue())
        hub.hf_hub_download.assert_not_called()

    def test_fused_keeps_merges_and_figure_coordinates(self):
        text = ("<|det|>text [0,0,9,9]<|/det|>Hello<MERGE><PAGE>world\n"
                "<|det|>table [0,0,9,9]<|/det|><table><tr><td>A</td></tr>"
                "<MERGE><PAGE><tr><td>B</td></tr></table>\n"
                "<|det|>image [1,2,3,4]<|/det|>")
        self.assertEqual(score.mpdoc_unlimited(text), "Hello world\n\n"
                         "<table><tr><td>A</td></tr><tr><td>B</td></tr></table>\n\n"
                         "![](page3_1_2_3_4.jpg)")

    def test_page_join_keeps_merged_blocks_and_grounded_figures(self):
        pages = ["one\n\n<table><tr><td>A</td></tr><tr><td>B</td></tr></table>",
                 "<|ref|>image<|/ref|><|det|>[[1,2,3,4]]<|/det|>\n"
                 "<|ref|>text<|/ref|><|det|>[[1,2,3,4]]<|/det|>two"]
        self.assertEqual(score.mpdoc_join_pages(pages), pages[0] + "\n\n![](page2_1_2_3_4.jpg)\n\ntwo")

    def test_report_includes_seven_columns_and_counts_chunk_caps(self):
        self.assertTrue(score.mpdoc_cut_short({"chunks": [
            {"generated_tokens": 6, "token_cap": 6}, {"generated_tokens": 1, "token_cap": 6}]}))
        self.assertFalse(score.mpdoc_cut_short({"chunks": [{"generated_tokens": 5, "token_cap": 6}]}))
        raw = {"figure": {"all": {"FigureF1": {"all": 0.25}}}}
        self.assertEqual(len(score.mpdoc_scores(raw)), 7)
        self.assertEqual(score.mpdoc_scores(raw)["Figure F1"], 0.25)
        self.assertIsNone(score.mpdoc_scores(raw)["Text Edit"])

    def test_probe_requires_cross_page_and_figure_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            result = Path(directory)
            fetch.write_json(result / "text_relation_result.json", [{"cross_page_tp": 1}])
            fetch.write_json(result / "table_relation_result.json", [{"tp": 3, "cross_page_tp": 0}])
            fetch.write_json(result / "figure_result.json", [{"matched_count": 2}])
            self.assertEqual(score.mpdoc_probe_matches(result), {
                "Truncated Text Edit": 1, "Truncated Table TEDS": 0, "Figure F1": 2,
            })

    def test_fused_leading_marker_and_next_page_detection(self):
        text = ("<PAGE><|det|>text [0,0,9,9]<|/det|>the first part\n"
                "<PAGE><MERGE><|det|>text [0,0,9,9]<|/det|> of the sentence\n"
                "<|det|>image [1,2,3,4]<|/det|>")
        self.assertEqual(score.mpdoc_unlimited(text),
                         "the first part of the sentence\n\n![](page2_1_2_3_4.jpg)")

    def test_result_records_provenance_and_document_totals(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            pin = fetch.read_json(fetch.MPDOC_PIN)
            root, run = base / "data", base / "run"
            source = fetch.mpdoc_source(root, pin)
            source.mkdir(parents=True)
            run.mkdir()
            image = root / "images/fake/page_1.jpg"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"sample")
            fetch.write_json(source / "MPDocBench.json", [{"page_info": {
                "image_path": "fake.pdf", "images_list": ["images/fake/page_1.jpg"],
            }}])
            (run / "fake.md").write_text("Sample")
            fetch.write_json(run / "fake.stats.json", {"chunks": [
                {"generated_tokens": 32, "token_cap": 32, "output_bytes": 6},
            ]})
            result = base / "toolkit-result"
            fetch.write_json(result / "metric_result.json", {
                "figure": {"all": {"FigureF1": {"all": 0.25}}},
            })
            metadata = {key: "sample" for key in score.OMNIDOC_FIELDS}
            metadata.update(executable_sha256="a" * 64, pack_revision="revision",
                            settings={"generation": "fused", "chunk_pages": 28, "token_cap": 32}, image_sha256={
                                "fake/page_1.jpg": fetch.sha256(image),
                            })
            with patch.object(score, "run_mpdoc_toolkit", return_value=result), \
                    patch.object(score, "BENCH", base), patch("builtins.print"):
                score.score_mpdocbench(root, run, metadata)
            report = fetch.read_json(base / "results/run.json")
            self.assertEqual((report["documents_scored"], report["documents_total"]), (1, 420))
            self.assertEqual(report["cut_short_documents"], 1)
            self.assertEqual(report["executable_sha256"], "a" * 64)
            self.assertEqual(report["toolkit_commit"], pin["toolkit_commit"])
            self.assertEqual(report["zip_sha256"], pin["zip"]["sha256"])
            self.assertEqual(report["slidevqa_revision"], pin["slidevqa"]["revision"])
            self.assertFalse(report["slidevqa_present"])
            self.assertEqual(len(report["scores"]), 7)
            self.assertNotIn("Overall", report["scores"])
            self.assertNotIn("fake", str(report))

    def _scored(self, base, annotated, recorded, on_disk, probe=None, cap=32, probe_docs=None):
        root, run = base / "data", base / "run"
        source = fetch.mpdoc_source(root, fetch.read_json(fetch.MPDOC_PIN))
        source.mkdir(parents=True)
        run.mkdir()
        hashes = {}
        for name in on_disk:
            image = root / f"images/{name}/page_1.jpg"
            image.parent.mkdir(parents=True)
            image.write_bytes(name.encode())
            hashes[f"{name}/page_1.jpg"] = fetch.sha256(image)
        fetch.write_json(source / "MPDocBench.json", [{"page_info": {
            "image_path": f"{name}.pdf", "images_list": [f"images/{name}/page_1.jpg"],
        }} for name in annotated])
        for name in recorded:
            (run / f"{name}.md").write_text("Sample")
            fetch.write_json(run / f"{name}.stats.json", {"chunks": [
                {"generated_tokens": 1, "token_cap": cap, "output_bytes": 6}]})
        if probe is not None:
            fetch.write_json(run / "mpdocbench-probe.json", {"unsupported": probe})
        result = base / "toolkit-result"
        fetch.write_json(result / "metric_result.json", {
            "figure": {"all": {"FigureF1": {"all": 0.25}}}})
        metadata = {key: "sample" for key in score.OMNIDOC_FIELDS}
        metadata.update(executable_sha256="a" * 64, pack_revision="revision",
                        settings={"generation": "fused", "chunk_pages": 28, "token_cap": 32},
                        image_sha256={f"{name}/page_1.jpg": hashes.get(f"{name}/page_1.jpg", "0" * 64)
                                      for name in recorded})
        with patch.object(score, "run_mpdoc_toolkit", return_value=result), \
                patch.object(score, "BENCH", base), patch("builtins.print"):
            score.score_mpdocbench(root, run, metadata, probe_docs)
        if probe_docs is not None:
            return fetch.read_json(run / "mpdocbench-probe.json")
        return fetch.read_json(base / "results/run.json")

    def test_scores_only_the_documents_the_run_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            report = self._scored(Path(directory), ["kept", "added"], ["kept"], ["kept", "added"])
            self.assertEqual(report["documents_scored"], 1)

    def test_a_recorded_page_missing_from_the_cache_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "no longer holds 1 page.*gone/page_1.jpg"):
                self._scored(Path(directory), ["kept", "gone"], ["kept", "gone"], ["kept"])

    def test_a_document_made_under_another_token_cap_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "token cap"):
                self._scored(Path(directory), ["kept"], ["kept"], ["kept"], cap=64)

    def test_a_probe_ignores_missing_pages_of_other_documents(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(score, "mpdoc_probe_matches", return_value={}):
                report = self._scored(Path(directory), ["kept", "gone"], ["kept", "gone"], ["kept"],
                                      probe_docs=["kept"])
            self.assertEqual(report["documents_probed"], 1)

    def test_probe_zero_matches_stay_apart_from_unsupported(self):
        with tempfile.TemporaryDirectory() as directory:
            report = self._scored(Path(directory), ["kept"], ["kept"], ["kept"], probe=["Figure F1"])
            self.assertNotIn("Figure F1", report["unsupported"])
            self.assertEqual(report["probe_zero_matches"], ["Figure F1"])

    def test_fused_figure_page_numbers_restart_at_chunk_boundary(self):
        first = "<PAGE>Café"
        second = "<PAGE><|det|>image [1,2,3,4]<|/det|>"
        stats = {"chunks": [{"output_bytes": len(part.encode())} for part in (first, second)]}
        self.assertEqual(score.mpdoc_fused_document(first + "<PAGE>" + second + "\n", stats, 28),
                         "Café\n\n![](page29_1_2_3_4.jpg)")


class MPDocBenchRequirementsTests(unittest.TestCase):
    # The release at the pinned commit imports these at module load (pdf_validation.py ->
    # dataset/utils/metrics), so the evaluator exits before scoring without them.
    EAGER = {"evaluate": "evaluate", "skimage": "scikit-image", "Levenshtein": "python-levenshtein"}

    def test_requirements_cover_the_release_eager_imports(self):
        names = {line.split("==")[0].strip().lower()
                 for line in (fetch.BENCH / "mpdocbench-requirements.txt").read_text().splitlines()
                 if line.strip() and not line.startswith("#")}
        for module, distribution in self.EAGER.items():
            self.assertIn(distribution, names, f"{module} is imported eagerly by the evaluator")
