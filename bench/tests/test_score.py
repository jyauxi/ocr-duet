from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bench import fetch, score


class FoxTests(unittest.TestCase):
    def test_precision_uses_distinct_reference_words_as_denominator(self):
        # One of two reference words was found. Output-side precision would be 1/3.
        self.assertEqual(score.fox_metrics("red red blue", "red green yellow")["precision"], 0.5)

    def test_english_split_and_no_normalization(self):
        metrics = score.fox_metrics("one\ntwo  three\tfour", "one  two\tthree\nfour")
        self.assertEqual(metrics["precision"], 1)
        self.assertGreater(metrics["edit_distance"], 0)
        self.assertEqual(score.fox_metrics("one", "One")["precision"], 0)
        self.assertEqual(score.fox_metrics("one,", "one")["precision"], 0)

    def test_character_edit_distance_with_unequal_lengths_and_empty_strings(self):
        self.assertEqual(score.normalized_edit_distance("kitten", "sitting"), 3 / 7)
        self.assertEqual(score.normalized_edit_distance("café", "cafe"), 1 / 4)
        self.assertEqual(score.normalized_edit_distance("", "word"), 1)
        self.assertEqual(score.normalized_edit_distance("", ""), 0)

    def test_bucket_edges(self):
        self.assertIsNone(score.bucket(599))
        for low in range(600, 1300, 100):
            with self.subTest(low=low):
                self.assertEqual(score.bucket(low), f"{low}-{low + 100}")
                self.assertEqual(score.bucket(low + 99), f"{low}-{low + 100}")
        self.assertEqual(score.bucket(1300), "1200-1300")
        self.assertIsNone(score.bucket(1301))

    def test_fox_report_groups_counts_and_keeps_out_of_subset_pages(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fetch.write_json(root / fetch.FOX_DIR / "en_page_ocr.json", [
                {"image": "a.png", "conversations": [{"value": "Read"}, {"value": "one two"}]},
                {"image_path": "en_pdf_png/b.png", "ground_truth": "two"},
                {"image": ["c.png"], "text": "extra"},
            ])
            (root / score.FOX_COUNTS).write_text("600\t/cache/a.txt\n700\tb.txt\n1301\tc.txt\n")
            for stem, text in {"a": "<center>one</center>", "b": "two", "c": ""}.items():
                (root / f"{stem}.md").write_text(text)

            report = score.score_fox(root, root)
            self.assertEqual(report["buckets"]["600-700"]["precision"], 0.5)
            self.assertEqual(report["buckets"]["700-800"]["precision"], 1)
            self.assertIsNone(report["buckets"]["800-900"]["precision"])
            self.assertEqual(report["subset_600_1300"]["precision"], 0.75)
            self.assertEqual(report["all"]["precision"], 0.5)
            self.assertEqual(report["all"]["pages"], 3)


class MarkupTests(unittest.TestCase):
    def test_strips_grounding_and_center_tags_preserving_read_text(self):
        text = ("<|ref|>heading<|/ref|><|det|>[[0, 1,\n2, 3]]<|/det|>"
                "<center>Read <|ref|>this<|/ref|></center>")
        self.assertEqual(score.strip_model_markup(text), "Read this")


class OmniDocMarkupTests(unittest.TestCase):
    def test_deepseek_removes_equation_labels_only_inside_displays(self):
        text = (r"Inline \quad (keep)" "\n" r"\[ x^2 \quad (1) + y \quad (2) \]"
                "\n" r"\[z" "\n" r"\quad (3)\]")
        self.assertEqual(score.omnidoc_deepseek(text),
                         "Inline \\quad (keep)\n\\[x^2  + y\\]\n\\[z\n\\quad (3)\\]")

    def test_deepseek_removes_paired_layout_tags_and_folds_blank_lines(self):
        text = ("<|ref|>title<|/ref|><|det|>[[1, 2,\n3, 4]]<|/det|>\n"
                "<center>Title</center>\n\n"
                "<|ref|>text<|/ref|><|det|>[[5, 6, 7, 8]]<|/det|>\nBody\n")
        self.assertEqual(score.omnidoc_deepseek(text), "\nTitle\n\nBody\n")

    def test_deepseek_uses_batch_cleanup_only_when_an_adjacent_pair_matches(self):
        text = "<|ref|>title<|/ref|>\n<|det|>[[1, 2, 3, 4]]<|/det|>\n\n\n<center>Title</center>"
        self.assertEqual(score.omnidoc_deepseek(text), text)

    def test_unlimited_joins_text_blocks_and_skips_the_image_marker_line(self):
        text = ("<|det|>title<|/det|> Title \n"
                "<|det|>image [2, 3, 4, 5]<|/det|>![image](synthetic.png)\n"
                "Untagged continuation  \n"
                "<|det|>ref_text [3, 4, 5, 6]<|/det|>First line\n\n  Second line\t\n"
                "<|det|>table [4, 5, 6, 7]<|/det|><table>\n<tr></tr>\n</table>")
        self.assertEqual(score.omnidoc_unlimited(text),
                         "Title\nUntagged continuation\n\nFirst line\n  Second line"
                         "\n\n<table>\n<tr></tr>\n</table>")

    def test_unlimited_handles_untagged_text_and_empty_blocks(self):
        self.assertEqual(score.omnidoc_unlimited("plain text"), "plain text")
        self.assertEqual(score.omnidoc_unlimited("<|det|>image [0, 0, 1, 1]<|/det|>"), "")


def synthetic_metrics():
    metrics = {
        category: {
            "all": {"Edit_dist": {"ALL_page_avg": index / 20}},
            "page": {"Edit_dist": {
                "ALL": 0.99, "language: english": index / 10,
                "language: simplified_chinese": index / 5, "data_source: book": 0.33,
                "layout: single_column": 0.34, "language: synthetic-0000.png": 0.77,
                "synthetic-0000.png": 0.8,
            }},
            "group": {"Edit_dist": {"language: english": 0.88}},
        }
        for index, category in enumerate(("text_block", "display_formula", "table", "reading_order"), 1)
    }
    metrics["table"]["page"]["TEDS"] = {"ALL": 0.81, "data_source: book": 0.84}
    metrics["table"]["page"]["TEDS_structure_only"] = {"ALL": 0.92}
    metrics["table"]["metric_debug"] = {"TEDS": {
        "timeout_case_count": 3, "timeout_cases": ["synthetic-0000.png"],
    }}
    metrics["match_debug"] = {
        "text_match_fallback_counts": {"quick_match_timeout": 2, "page_timeout": 1},
        "text_match_fallback_pages": {"page_timeout": ["synthetic-0000.png"]},
    }
    return metrics


class OmniDocReaderTests(unittest.TestCase):
    def test_v10_reads_the_language_splits_and_means_four_edit_distances(self):
        scores, groups = score.omnidoc_scores("v1.0", synthetic_metrics(),
                                             {"language: english", "data_source: book"})
        self.assertEqual(scores, {
            "english": {"text_block": 0.1, "display_formula": 0.2, "table": 0.3,
                        "reading_order": 0.4, "overall": 0.25},
            "simplified_chinese": {"text_block": 0.2, "display_formula": 0.4, "table": 0.6,
                                   "reading_order": 0.8, "overall": 0.5},
        })
        self.assertEqual(groups["table"], {"Edit_dist": {
            "language: english": 0.3, "data_source: book": 0.33,
        }})

    def test_v15_and_v16_read_page_averages_and_scale_overall_table_scores(self):
        for version in ("v1.5", "v1.6"):
            with self.subTest(version=version):
                scores, groups = score.omnidoc_scores(version, synthetic_metrics(),
                                                      {"data_source: book"})
                self.assertEqual(scores, {
                    "text_block": 0.05, "display_formula": 0.1, "table": 0.15, "reading_order": 0.2,
                    "TEDS": 81.0, "TEDS_structure_only": 92.0,
                })
                self.assertEqual(groups["table"]["TEDS"], {"data_source: book": 0.84})

    def test_sample_can_lack_a_language_or_table_scores(self):
        metrics = synthetic_metrics()
        metrics["table"]["page"] = {}
        metrics["table"]["all"]["Edit_dist"]["ALL_page_avg"] = "NaN"
        scores, _ = score.omnidoc_scores("v1.0", metrics, set())
        self.assertIsNone(scores["english"]["overall"])
        scores, _ = score.omnidoc_scores("v1.5", metrics, set())
        self.assertIsNone(scores["table"])
        self.assertIsNone(scores["TEDS"])


FAKE_TOOLKIT = """
import argparse
import json
import os
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--config", type=Path, required=True)
args = parser.parse_args()
assert os.environ["HF_HUB_OFFLINE"] == "1"
assert Path.cwd() == Path(__file__).resolve().parent
assert Path.cwd().parent == args.config.parent
task = json.loads(args.config.read_text())["end2end_eval"]
dataset = task["dataset"]
assert dataset["dataset_name"] == "end2end_dataset"
assert dataset["match_method"] == "quick_match"
predictions = Path(dataset["prediction"]["data_path"])
pages = json.loads(Path(dataset["ground_truth"]["data_path"]).read_text())
assert set(p.name for p in predictions.iterdir()) == {
    Path(p["page_info"]["image_path"]).stem + ".md" for p in pages
}
version = predictions.name.removeprefix("pred-")
metrics = task["metrics"]
for name in ("text_block", "display_formula", "reading_order"):
    assert metrics[name]["metric"] == ["Edit_dist"]
assert metrics["table"]["metric"] == (["Edit_dist"] if version == "v1.0" else ["TEDS", "Edit_dist"])
if version == "v1.6":
    assert dataset["match_workers"] == metrics["table"]["teds_workers"] == 4
else:
    assert "match_workers" not in dataset and "teds_workers" not in metrics["table"]
if version == "v1.0":
    print("Time out for plain text match of synthetic-0000.png, match_gt2pred_simple will be used.")
result = Path("result") / f"{predictions.name}_quick_match_metric_result.json"
result.write_bytes(Path("metrics-fixture.json").read_bytes())
"""


class OmniDocScoringTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dataset = self.root / "omnidocbench"
        self.run = self.root / "a run"
        self.run.mkdir()
        self.pin_path = self.root / "pins.json"
        self.pins = {}
        self.metadata = {
            "benchmark": "omnidocbench", "model": "unlimited", "mode": "gundam",
            "pack": "example/pack-name", "pack_revision": "model-rev",
            "ocrduet_commit": "app-rev", "engine_commit": "engine-rev",
            "settings": {"prompt": "document parsing.", "ngramSize": 35, "windowSize": 128,
                         "exemptTokenIDs": [], "totalLength": 32768, "tileCap": 32,
                         "extra": "synthetic-0000.png"},
            "image_sha256": {}, "extra": {"synthetic-0000.png": "private"},
        }

    def make_dataset(self, version, count):
        directory = self.dataset / version
        ground_truth = directory / "OmniDocBench.json"
        names = [f"synthetic-{i:04d}.png" for i in range(count)]
        fetch.write_json(ground_truth, [
            {"page_info": {"image_path": name, "page_attribute": {
                "data_source": "book", "language": "english",
            }}} for name in names
        ])
        images = dict.fromkeys(names, "a" * 64)
        fetch.write_json(directory / "manifest.json", images)
        self.pins[version] = {"revision": "data-rev", "toolkit_commit": "toolkit-rev",
                              "ground_truth_sha256": fetch.sha256(ground_truth)}
        toolkit = self.dataset / "toolkit" / version
        source = toolkit / "source"
        fetch.write_json(source / "metrics-fixture.json", synthetic_metrics())
        (source / "pdf_validation.py").write_text(FAKE_TOOLKIT)
        (source / "result").mkdir()
        (source / "result" / "untouched").touch()
        python = toolkit / "venv/bin/python"
        python.parent.mkdir(parents=True)
        python.symlink_to(sys.executable)
        return images

    def write_run(self, images, text="<|det|>text [0, 0, 1, 1]<|/det|>Hello"):
        self.metadata["image_sha256"] = images
        for name in images:
            (self.run / f"{Path(name).stem}.md").write_text(text, encoding="utf-8")

    def invoke(self):
        fetch.write_json(self.run / "run.json", self.metadata)
        fetch.write_json(self.pin_path, self.pins)
        with (patch.object(score, "BENCH", self.root), patch.object(score, "OMNIDOC_PIN", self.pin_path),
              patch.dict("os.environ", {"OCRDUET_BENCH_DIR": str(self.root)}),
              patch.object(score.os, "cpu_count", return_value=9),
              patch.object(sys, "argv", ["score.py", "omnidocbench", str(self.run)]),
              redirect_stdout(StringIO())):
            score.main()

    def test_full_run_scores_each_version_and_leaves_extra_predictions_out_of_v15(self):
        self.make_dataset("v1.5", 1355)
        images = self.make_dataset("v1.6", 1651)
        self.write_run(images)
        self.invoke()
        for version, count, timeouts in (
            ("v1.5", 1355, None),
            ("v1.6", 1651, {"quick_match_timeout": 2, "page_timeout": 1, "teds_timeout_cases": 3}),
        ):
            with self.subTest(version=version):
                result = self.root / "results" / f"omnidocbench-{version}.unlimited.pack-name.gundam.json"
                self.assertNotIn("synthetic-", result.read_text())
                report = fetch.read_json(result)
                self.assertEqual(report["page_count"], count)
                self.assertEqual(report["timeout_fallback_counts"], timeouts)
                self.assertEqual(report["groups"]["text_block"]["Edit_dist"],
                                 {"data_source: book": 0.33, "language: english": 0.1})
                self.assertEqual(report["pack"], "example/pack-name")
                self.assertEqual(report["engine_commit"], "engine-rev")
                self.assertEqual(report["ground_truth_sha256"], self.pins[version]["ground_truth_sha256"])
                self.assertNotIn("image_sha256", report)
                preds = self.run / f"pred-{version}"
                self.assertEqual(len(list(preds.glob("*.md"))), count)
                self.assertEqual((preds / "synthetic-0000.md").read_text(), "Hello")
                shared = self.dataset / "toolkit" / version / "source/result"
                self.assertEqual(list(shared.iterdir()), [shared / "untouched"])

    def test_v10_dispatches_from_metadata_and_counts_reported_plain_text_fallbacks(self):
        images = self.make_dataset("v1.0", 1)
        self.metadata.update(benchmark="omnidocbench-v1.0", model="deepseek", mode="base")
        self.write_run(images, "<|ref|>title<|/ref|><|det|>[[0, 0, 1, 1]]<|/det|><center>Hello</center>")
        self.invoke()
        result = self.root / "results/omnidocbench-v1.0.deepseek.pack-name.base.json"
        self.assertNotIn("synthetic-", result.read_text())
        self.assertEqual(fetch.read_json(result)["timeout_fallback_counts"],
                         {"plain_text_match_timeout": 1})
        self.assertEqual((self.run / "pred-v1.0/synthetic-0000.md").read_text(), "Hello")

    def test_refuses_missing_page_and_mismatched_sha_before_running_toolkit(self):
        images = self.make_dataset("v1.6", 2)
        self.write_run(dict(list(images.items())[:1]))
        for expected in ("missing ground-truth page output", "SHA-256 mismatch"):
            with self.subTest(expected=expected):
                error = StringIO()
                with redirect_stderr(error), self.assertRaises(SystemExit) as failure:
                    self.invoke()
                self.assertEqual(failure.exception.code, 1)
                self.assertIn(expected, error.getvalue())
                self.assertEqual(list(self.run.glob("score-*")), [])
            missing = "synthetic-0001.png"
            (self.run / f"{Path(missing).stem}.md").write_text("")
            self.metadata["image_sha256"][missing] = "b" * 64

    def test_sample_cuts_each_version_and_keeps_reports_under_fresh_scoring_folders(self):
        self.make_dataset("v1.5", 2)
        images = self.make_dataset("v1.6", 4)
        sample_names = ["synthetic-0000.png", "synthetic-0003.png"]
        self.write_run({name: images[name] for name in sample_names})
        (self.run / "synthetic-0001.md").write_text("Stray prediction")
        self.metadata["sample"] = 2
        self.invoke()
        self.invoke()

        for version, expected in (("v1.6", sample_names), ("v1.5", sample_names[:1])):
            attempts = list(self.run.glob(f"score-{version}-*"))
            self.assertEqual(len(attempts), 2)
            for attempt in attempts:
                pages = fetch.read_json(attempt / "OmniDocBench.json")
                self.assertEqual([page["page_info"]["image_path"] for page in pages], expected)
                result, = attempt.glob("*.sample.json")
                self.assertNotIn("synthetic-", result.read_text())
                self.assertEqual(fetch.read_json(result)["page_count"], len(expected))
            self.assertEqual(len(list((self.run / f"pred-{version}").glob("*.md"))), len(expected))
        self.assertFalse((self.root / "results").exists())


class AliceTests(unittest.TestCase):
    def parse(self, text):
        return score.alice_page(Path("page-001.jpg"), text)

    def test_known_wikitext_templates(self):
        for sample, expected in (
            ("{{hws|por|portion}}", "por-"),
            ("{{hwe|tion|portion}}", "tion"),
            ("{{hws|s=over-|e=keen|hyph=}}", "over-"),
            ("{{hwe|s=over-|e=keen}}", "keen"),
            ("{{lps |hws=signal— |hwe=return}}", "signal-"),
            ("{{lpe |hws=signal— |hwe=return}}", "return"),
        ):
            with self.subTest(sample=sample):
                page = self.parse(sample)
                self.assertEqual(page.body, expected)
                self.assertEqual(page.unknown_templates, {})

    def test_text_wrappers_keep_the_designated_positional_argument(self):
        for name in (
            "sc", "C", "larger", "asc", "xx-larger", "xxxl", "x-larger", "smaller",
            "x-smaller", "sp", "bl", "float left", "float right", "block center",
            "block left", "italic block", "l", "SIC",
        ):
            with self.subTest(name=name):
                page = self.parse("{{" + name + "|style=wide|{{l|Copper tile}}|ignored}}")
                self.assertEqual(page.body, "COPPER TILE" if name in ("sc", "asc") else "Copper tile")
                self.assertEqual(page.unknown_templates, {})
        page = self.parse("{{font-size-x|95%|{{l|Copper tile}}|ignored}}")
        self.assertEqual(page.body, "Copper tile")
        self.assertEqual(page.unknown_templates, {})

    def test_small_capitals_are_compared_as_capitals(self):
        page = self.parse("{{c|{{asc|A long tale.}}}}\n\n{{sc|They}} sat down.")
        self.assertEqual(page.body, "A LONG TALE. THEY sat down.")

    def test_overfloat_image_keeps_nested_items_in_numeric_order(self):
        page = self.parse(
            "{{overfloat image|image=[[File:Map.png|center|400px]]|item10=Close the hatch."
            "|item2={{block left|Mark the trail.}}|item1={{block left|Check the compass.}}"
            "|x1=190|y1=280}}"
        )
        self.assertEqual(page.body, "Check the compass. Mark the trail. Close the hatch.")
        self.assertEqual(page.unknown_templates, {})

    def test_layout_templates_leave_only_the_image_caption(self):
        for name in (
            "gap", "nop", "rule", "wsp", "clear", "anchor", "***", "bar",
            "block center/s", "block center/e", "italic block/s", "italic block/e",
            "all small caps block/s", "all small caps block/e", "TOC begin", "TOC end",
            "img float", "Macmillan and Company roundel",
        ):
            with self.subTest(name=name):
                page = self.parse("{{" + name + "|width=100|unused}}")
                self.assertEqual(page.body, "")
                self.assertEqual(page.unknown_templates, {})
        page = self.parse("{{img float|file=Map.png|cap={{l|Trail map}}|width=100}}")
        self.assertEqual(page.body, "Trail map")
        self.assertEqual(page.unknown_templates, {})

    def test_punctuation_templates(self):
        unknown = {}
        self.assertEqual(
            score.reduce_wikitext("{{fqm}}Wind{{longdash}}{{'}}''turn''{{'}}{{fqm|!}}", unknown),
            "\"Wind—'turn'!",
        )
        self.assertEqual(unknown, {})

    def test_running_header_and_toc_row_keep_nonempty_fields(self):
        page = self.parse("<noinclude>{{rh|14||{{l|Trail Notes}}}}</noinclude>"
                          "{{TOC row 1-dot-1|A.|Over the ridge|14}}")
        self.assertEqual(page.header, "14 Trail Notes")
        self.assertEqual(page.body, "A. Over the ridge 14")
        self.assertEqual(page.unknown_templates, {})
        self.assertEqual(score.alice_metrics(page, "14 Trail Notes\nA. Over the ridge 14"),
                         {"word_recall": 1, "edit_distance": 0})

    def test_drops_category_and_media_links_but_keeps_normal_links(self):
        page = self.parse("[[Category:Private|Hidden]] [[File:Map.jpg|Map]] "
                          "[[image:Trail.jpg|Trail]] [[Hill|The ridge]]")
        self.assertEqual(page.body, "The ridge")
        self.assertEqual(page.unknown_templates, {})

    def test_keeps_poem_text_and_removes_line_indents(self):
        page = self.parse("<poem class=\"verse\">::Up the ridge\n"
                          " : Past the cairn: turn west</poem>\n:Down to the creek")
        self.assertEqual(page.body, "Up the ridge Past the cairn: turn west Down to the creek")

    def test_noinclude_parts_become_header_and_footer(self):
        page = self.parse('<noinclude><pagequality level="4" />{{c|Header 19}}</noinclude>'
                          'Body text<noinclude>Footer 19</noinclude>')
        self.assertEqual((page.header, page.body, page.footer),
                         ("Header 19", "Body text", "Footer 19"))
        self.assertEqual(self.parse("Body<noinclude>Footer</noinclude>").footer, "Footer")
        self.assertEqual(self.parse("<noinclude>Header</noinclude>Body").header, "Header")
        self.assertEqual(self.parse("<noinclude>Header</noinclude>").body, "")

    def test_unknown_templates_use_last_argument_and_are_counted(self):
        page = self.parse("{{Custom|ignore|text={{l|Visible}}}} {{custom|Again}} {{empty}}")
        self.assertEqual(page.body, "Visible Again")
        self.assertEqual(page.unknown_templates, {"custom": 2, "empty": 1})

    def test_drops_fuzzy_edges_with_ocr_errors_in_page_numbers(self):
        page = self.parse("<noinclude>STORY 18</noinclude>Body line<noinclude>18</noinclude>")
        self.assertEqual(score.alice_metrics(page, "ST0RY 13\nBody line\n13"),
                         {"word_recall": 1, "edit_distance": 0})
        self.assertFalse(score.edge_matches("Body line", page.header))
        self.assertTrue(score.edge_matches("abXYZ", "abcdZ"))  # Similarity exactly 0.6.
        self.assertFalse(score.edge_matches("abXYW", "abcdZ"))

    def test_drops_a_header_or_footer_printed_as_two_lines(self):
        page = self.parse("<noinclude>{{rh|12|TRAIL NOTES.}}</noinclude>Body line"
                          "<noinclude>{{rh||FOOT NOTE|5}}</noinclude>")
        self.assertEqual(page.header, "12 TRAIL NOTES.")
        self.assertEqual(score.alice_metrics(page, "12\nTRAIL NOTES.\nBody line\nFOOT NOTE\n5"),
                         {"word_recall": 1, "edit_distance": 0})

    def test_a_one_line_header_does_not_take_a_short_body_line_with_it(self):
        page = self.parse("<noinclude>DOWN THE RABBIT-HOLE.</noinclude>Said\n\nmore")
        self.assertEqual(score.edge_line_count(["DOWN THE RABBIT-HOLE.", "Said", "more"],
                                               page.header), 1)
        self.assertEqual(score.edge_line_count(["Body", "only"], page.header), 0)

    def test_normalizes_line_end_hyphens_punctuation_and_whitespace(self):
        self.assertEqual(score.normalize("  “It’s  re- \r\n printed”—yes\t indeed.  "),
                         "\"It's reprinted\"-yes indeed.")
        self.assertEqual(score.normalize("re-printed"), "re-printed")
        self.assertEqual(score.normalize("said—\nthen"), "said- then")

    def test_alice_recall_counts_repeated_words(self):
        page = self.parse("rain rain sun")
        self.assertEqual(score.alice_metrics(page, "rain sun")["word_recall"], 2 / 3)

    def test_alice_report_scores_validated_body_pages_from_chapter_one(self):
        pin = {"pages": {number: {"level": level} for number, level in
                         [("6", 4), ("5", 4), ("2", 0), ("4", 4), ("1", 4), ("3", 4)]}}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fetch.write_json(root / "alice-scan.json", pin)
            fetch.write_json(root / "source.json", pin)
            (root / "texts").mkdir()
            for stem, text in {
                "page-001": "Contents mention CHAPTER I.",
                "page-002": "CHAPTER I. Unvalidated draft",
                "page-003": "A map of the trail",
                "page-004": "<noinclude>Page 1</noinclude>{{c|CHAPTER I.}}\nThe trail opened.",
                "page-005": "<noinclude>Header only</noinclude>[[File:Map.jpg]]",
                "page-006": "{{custom|The path curved.}}",
            }.items():
                (root / "texts" / f"{stem}.wikitext").write_text(text)
            (root / "page-004.md").write_text("Page 1\nCHAPTER I. The trail opened.")
            (root / "page-006.md").write_text("The path curved.")
            with patch.object(score, "BENCH", root):
                report = score.score_alice(root, root)

        self.assertEqual(list(report["pages"]), ["page-004", "page-006"])
        self.assertEqual(report["overall"], {"pages": 2, "word_recall": 1, "edit_distance": 0})
        self.assertEqual(report["unknown_templates"], {"custom": 1})


class OCR2ParsingTests(unittest.TestCase):
    def test_per_page_block_parser_preserves_title_table_and_reading_order(self):
        from bench.score import OMNIDOC_CLEANERS

        raw = (
            "<PAGE><BLOCK>title<LEVEL2>[0, 1, 2, 3]<FORK>Quarterly results\n"
            "<BLOCK>image[0, 1, 2, 3]<FORK>diagram\n"
            "<BLOCK>cross_table[1, 2, 3, 4]<FORK><table><tr><td>42</td></tr></table>\n"
            "<BLOCK>append_text[0, 1, 2, 3]<FORK>Reported figures"
        )
        self.assertEqual(
            OMNIDOC_CLEANERS["unlimited-ocr-2"](raw),
            "## Quarterly results\n\n<table><tr><td>42</td></tr></table>\n\nReported figures",
        )
        self.assertEqual(OMNIDOC_CLEANERS["deepseek-ocr-2"]("Plain text"), "Plain text")
