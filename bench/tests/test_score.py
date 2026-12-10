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
