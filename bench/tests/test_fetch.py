from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from bench import fetch


class FetchTests(unittest.TestCase):
    def test_bad_fox_checksum_removes_archive_before_extraction(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / fetch.FOX_ZIP
            with ZipFile(archive, "w") as zipped:
                zipped.writestr(f"{fetch.FOX_DIR}/en_page_ocr.json", "[]")
            with self.assertRaisesRegex(ValueError, "Fox SHA-256 mismatch"):
                fetch.fetch_fox(root)
            self.assertFalse(archive.exists())
            self.assertFalse((root / fetch.FOX_DIR).exists())

    def test_verified_fox_zip_cannot_escape_staging(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / fetch.FOX_ZIP
            with ZipFile(archive, "w") as zipped:
                zipped.writestr("../escape", "unsafe path")
            with patch.object(fetch, "FOX_SHA256", fetch.sha256(archive)):
                with self.assertRaisesRegex(ValueError, "Unsafe Fox ZIP member"):
                    fetch.fetch_fox(root)
            self.assertEqual(list(root.iterdir()), [archive])

    def test_bad_commons_checksum_stops_before_downloading(self):
        pin = {"file": "Example.djvu", "sha1": "expected"}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(fetch, "commons_info", return_value=("Example.djvu", {"sha1": "changed"})):
                with patch.object(fetch, "download") as download:
                    with self.assertRaisesRegex(ValueError, "Alice scan SHA-1 mismatch"):
                        fetch.fetch_alice(root, pin)
                    download.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_pin_records_commons_sha1_and_only_validated_revisions(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "alice-scan.json"
            index = [{"title": "Index:Example.djvu"}]
            pages = [
                {"title": "Page:Example.djvu/2", "proofread": {"quality": 0},
                 "revisions": [{"revid": 46}]},
                {"title": "Page:Example.djvu/1", "proofread": {"quality": 4},
                 "revisions": [{"revid": 45}]},
            ]
            commons = ("Example.djvu", {"sha1": "commons-value", "pagecount": 2})
            with (patch.object(fetch, "api", side_effect=[index, pages]),
                  patch.object(fetch, "commons_info", return_value=commons)):
                fetch.pin_alice(path)
            self.assertEqual(fetch.read_json(path), {
                "file": "Example.djvu", "sha1": "commons-value", "page_count": 2,
                "pages": {"1": {"level": 4, "revid": 45}, "2": {"level": 0}},
            })

    def test_alice_resumes_and_records_each_image_hash(self):
        pin = {"file": "Example.djvu", "sha1": "pinned", "page_count": 2,
               "pages": {"1": {"level": 4, "revid": 45}, "2": {"level": 0}}}
        revision = {"revisions": [{"revid": 45, "slots": {"main": {"content": "Sample"}}}]}

        def commons_info(file, properties, **params):
            if properties == "sha1":
                return file, {"sha1": "pinned"}
            number = params["iiurlparam"].split("-", 1)[0]
            return file, {"thumburl": f"https://example.invalid/{number}-1920px-Example.djvu.jpg"}

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (patch.object(fetch, "commons_info", side_effect=commons_info) as commons,
                  patch.object(fetch, "api", return_value=[revision]) as api,
                  patch.object(fetch, "download", side_effect=lambda url, path: path.write_bytes(b"image"))
                  as download, patch.object(fetch.time, "sleep")):
                (root / "images").mkdir()
                cached_image = root / "images/page-001.jpg"
                cached_image.write_bytes(b"cached image")
                fetch.fetch_alice(root, pin)
                fetch.fetch_alice(root, pin)

            api.assert_called_once_with(fetch.WIKISOURCE, revids=45, prop="revisions",
                                        rvprop="ids|content", rvslots="main")
            commons.assert_any_call("Example.djvu", "url", iiurlwidth=1920, iiurlparam="page2-1920px")
            download.assert_called_once()
            self.assertEqual((root / "texts/page-001.wikitext").read_text(), "Sample")
            self.assertFalse((root / "texts/page-002.wikitext").exists())
            self.assertEqual(fetch.read_json(root / "manifest.json"), {
                "page-001.jpg": fetch.sha256(cached_image),
                "page-002.jpg": fetch.sha256(root / "images/page-002.jpg"),
            })
