import hashlib
from io import StringIO
from pathlib import Path
import tempfile
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from bench import fetch, runmpdoc, score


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

    def test_unlimited2_keeps_document_merges_tables_and_figures(self):
        raw = (
            "<PAGE><BLOCK>cross_text[0,0,9,9]<FORK>Book"
            "<MERGE><BLOCK>text[0,0,9,9]<FORK>mark"
            "<BLOCK>cross_table[0,0,9,9]<FORK><table><tr><td>Header</td></tr>"
            "<tr><td>A</td></tr></table>"
            "<PAGE><BLOCK>append_text[0,0,9,9]<FORK>ed."
            "<BLOCK>append_table[0,0,9,9]<FORK><table><tr><td>Header</td></tr>"
            "<tr><td>B</td></tr></table>"
            "<BLOCK>figure[1,2,3,4]<FORK>"
        )
        stats = {"chunks": [{"output_bytes": len(raw.encode("utf-8"))}]}
        self.assertEqual(
            score.mpdoc_fused_document(raw + "\n", stats, None, model="unlimited-ocr-2"),
            "Bookmarked.\n\n<table><tr><td>Header</td></tr>"
            "<tr><td>A</td></tr><tr><td>B</td></tr></table>\n\n![](page2_1_2_3_4.jpg)",
        )

    def test_deepseek2_mpdoc_settings_and_page_command(self):
        settings = runmpdoc.settings_for("deepseek-ocr-2", "gundam")
        self.assertEqual(settings, {
            "generation": "per-page", "token_cap": 8192, "temperature": 0, "crop_mode": "gundam",
            "prompt": "<|grounding|>Convert the document to markdown.",
            "base_size": 1024, "tile_size": 768, "min_tiles": 1, "max_tiles": 6,
        })
        with tempfile.TemporaryDirectory() as directory, patch.object(runmpdoc.subprocess, "run") as cli:
            root = Path(directory)
            runmpdoc.run_documents(root, {"fake": (None, [root / "page_1.jpg"])},
                                   "ocrduet", "deepseek-ocr-2", "pack", "gundam")
            command = cli.call_args.args[0]
            self.assertEqual(command[2:], [
                "--model", "deepseek-ocr-2", "--model-path", "pack", "--mode", "gundam",
                "--out-dir", str(root / "fake"), "--prompt", settings["prompt"], "--max-tokens", "8192",
            ])

    def test_unlimited2_counts_a_capped_single_request(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pages = [root / f"page_{n}.jpg" for n in range(1, 31)]
            for tokens, cut_short in ((16383, False), (16384, True)):
                with self.subTest(tokens=tokens):
                    run = root / str(tokens)
                    run.mkdir()

                    def generate(command, *, stdout, check):
                        self.assertIn("--fused", command)
                        self.assertNotIn("--chunk-pages", command)
                        self.assertNotIn("--max-tokens", command)
                        self.assertEqual(len(list(Path(command[1]).iterdir())), 30)
                        stats_path = Path(command[command.index("--stats-file") + 1])
                        fetch.write_json(stats_path, {"chunks": [{
                            "generated_tokens": tokens, "token_cap": 16384, "output_bytes": 3,
                        }]})
                        stdout.write(b"doc")

                    with patch.object(runmpdoc.subprocess, "run", side_effect=generate) as cli:
                        runmpdoc.run_documents(run, {"fake": (None, pages)},
                                               "ocrduet", "unlimited-ocr-2", "pack", "gundam")
                    cli.assert_called_once()
                    self.assertEqual((run / "fake.md").read_bytes(), b"doc")
                    self.assertEqual(score.mpdoc_cut_short(fetch.read_json(run / "fake.stats.json")),
                                     cut_short)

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
                            settings={"generation": "fused", "chunk_pages": 28}, image_sha256={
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

            raw = "<PAGE><BLOCK>figure[1,2,3,4]<FORK>"
            (run / "fake.md").write_text(raw + "\n")
            fetch.write_json(run / "fake.stats.json", {"chunks": [
                {"generated_tokens": 16384, "token_cap": 16384, "output_bytes": len(raw.encode())},
            ]})
            metadata.update(model="unlimited-ocr-2",
                            settings=runmpdoc.settings_for("unlimited-ocr-2", "gundam"))
            with patch.object(score, "run_mpdoc_toolkit", return_value=result) as toolkit, \
                    patch.object(score, "BENCH", base), patch("builtins.print"):
                score.score_mpdocbench(root, run, metadata)
            predictions = toolkit.call_args.args[3]
            self.assertEqual((predictions / "fake.md").read_text(), "![](page1_1_2_3_4.jpg)")
            report = fetch.read_json(base / "results/run.json")
            self.assertEqual(report["cut_short_documents"], 1)
            self.assertEqual(report["two_chunk_documents"], 0)

    def test_fused_figure_page_numbers_restart_at_chunk_boundary(self):
        first = "<PAGE>Café"
        second = "<PAGE><|det|>image [1,2,3,4]<|/det|>"
        stats = {"chunks": [{"output_bytes": len(part.encode())} for part in (first, second)]}
        self.assertEqual(score.mpdoc_fused_document(first + "<PAGE>" + second + "\n", stats, 28),
                         "Café\n\n![](page29_1_2_3_4.jpg)")
