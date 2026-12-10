from pathlib import Path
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


class AliceTests(unittest.TestCase):
    def parse(self, text):
        return score.alice_page(Path("page-001.jpg"), text)

    def test_known_wikitext_templates(self):
        for sample, expected in (
            ("{{sc|Small Caps}}", "Small Caps"),
            ("{{c|Centered}}", "Centered"),
            ("{{larger|Large}}", "Large"),
            ("{{asc|All Small Caps}}", "All Small Caps"),
            ("{{hws|por|portion}}", "por-"),
            ("{{hwe|tion|portion}}", "tion"),
            ("{{hws|s=over-|e=keen|hyph=}}", "over-"),
            ("{{hwe|s=over-|e=keen}}", "keen"),
            ("[[File:Example.jpg|thumb|A caption]]", ""),
        ):
            with self.subTest(sample=sample):
                page = self.parse(sample)
                self.assertEqual(page.body, expected)
                self.assertEqual(page.unknown_templates, {})

    def test_noinclude_parts_become_header_and_footer(self):
        page = self.parse('<noinclude><pagequality level="4" />{{c|Header 19}}</noinclude>'
                          'Body text<noinclude>Footer 19</noinclude>')
        self.assertEqual((page.header, page.body, page.footer),
                         ("Header 19", "Body text", "Footer 19"))
        self.assertEqual(self.parse("Body<noinclude>Footer</noinclude>").footer, "Footer")
        self.assertEqual(self.parse("<noinclude>Header</noinclude>Body").header, "Header")
        self.assertEqual(self.parse("<noinclude>Header</noinclude>").body, "")

    def test_unknown_templates_use_last_argument_and_are_counted(self):
        page = self.parse("{{Custom|ignore|text={{sc|Visible}}}} {{custom|Again}} {{empty}}")
        self.assertEqual(page.body, "Visible Again")
        self.assertEqual(page.unknown_templates, {"custom": 2, "empty": 1})

    def test_drops_fuzzy_edges_with_ocr_errors_in_page_numbers(self):
        page = self.parse("<noinclude>STORY 18</noinclude>Body line<noinclude>18</noinclude>")
        self.assertEqual(score.alice_metrics(page, "ST0RY 13\nBody line\n13"),
                         {"word_recall": 1, "edit_distance": 0})
        self.assertFalse(score.edge_matches("Body line", page.header))
        self.assertTrue(score.edge_matches("abXYZ", "abcdZ"))  # Similarity exactly 0.6.
        self.assertFalse(score.edge_matches("abXYW", "abcdZ"))

    def test_normalizes_line_end_hyphens_punctuation_and_whitespace(self):
        self.assertEqual(score.normalize("  “It’s  re- \r\n printed”—yes\t indeed.  "),
                         "\"It's reprinted\"-yes indeed.")
        self.assertEqual(score.normalize("re-printed"), "re-printed")
        self.assertEqual(score.normalize("said—\nthen"), "said- then")

    def test_alice_recall_counts_repeated_words(self):
        page = self.parse("rain rain sun")
        self.assertEqual(score.alice_metrics(page, "rain sun")["word_recall"], 2 / 3)

    def test_alice_report_scores_only_validated_pages_with_body_text(self):
        pin = {"pages": {"1": {"level": 4}, "2": {"level": 4}, "3": {"level": 0}}}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fetch.write_json(root / "alice-scan.json", pin)
            fetch.write_json(root / "source.json", pin)
            (root / "texts").mkdir()
            (root / "texts/page-001.wikitext").write_text("{{custom|Real body}}")
            (root / "texts/page-002.wikitext").write_text("<noinclude>Header only</noinclude>")
            (root / "page-001.md").write_text("Real body")
            with patch.object(score, "BENCH", root):
                report = score.score_alice(root, root)

        self.assertEqual(list(report["pages"]), ["page-001"])
        self.assertEqual(report["overall"], {"pages": 1, "word_recall": 1, "edit_distance": 0})
        self.assertEqual(report["unknown_templates"], {"custom": 1})
