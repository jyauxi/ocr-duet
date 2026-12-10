import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
from tarfile import LNKTYPE, SYMTYPE, TarInfo, open as open_tar
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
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


class OmniDocBenchFetchTests(unittest.TestCase):
    image = b"sample image"

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.image_oid = hashlib.sha256(self.image).hexdigest()
        self.pins = {}
        self.responses = {}
        for version, revision in (("v1.6", "rev16"), ("v1.5", "rev15"), ("v1.0", "rev10")):
            names = ["sample page.png"]
            if version == "v1.6":
                names.append("another.png")
            self.add_ground_truth(version, revision, names)
            if version == "v1.5":
                continue
            resolve = f"{fetch.OMNIDOC_DATA}/resolve/{revision}"
            tree = f"{fetch.OMNIDOC_TREE}/{revision}/images?limit=1000"
            listing = [{"type": "file", "path": f"images/{name}", "oid": "git-oid",
                        "lfs": {"oid": self.image_oid}} for name in names]
            if version == "v1.6":
                next_page = f"{tree}&cursor=page%2B2"
                self.responses[tree] = json.dumps(listing[:1]).encode(), {
                    "Link": f'<{tree}>; rel="first", <{next_page}>; rel="next"',
                }
                self.responses[next_page] = json.dumps(listing[1:]).encode(), {}
                self.responses[f"{resolve}/images/another.png"] = self.image, {}
            else:
                self.responses[tree] = json.dumps(listing).encode(), {}
            self.responses[f"{resolve}/images/sample%20page.png"] = self.image, {}

    def add_ground_truth(self, version, revision, names):
        body = json.dumps([{"page_info": {"image_path": name}} for name in names]).encode()
        self.pins[version] = {"revision": revision, "page_count": len(names),
                              "ground_truth_sha256": hashlib.sha256(body).hexdigest()}
        self.responses[f"{fetch.OMNIDOC_DATA}/resolve/{revision}/OmniDocBench.json"] = body, {}

    def request(self, url):
        body, headers = self.responses[url]
        source = BytesIO(body)
        source.headers = headers
        return source

    def test_bad_ground_truth_checksum_stops_before_listing(self):
        from_url = f"{fetch.OMNIDOC_DATA}/resolve/rev16/OmniDocBench.json"
        self.responses[from_url] = b"[]", {}
        with patch.object(fetch, "request", side_effect=self.request) as request:
            with self.assertRaisesRegex(ValueError, "v1.6 ground truth SHA-256 mismatch"):
                fetch.fetch_omnidocbench(self.root, self.pins)
        request.assert_called_once_with(from_url)
        self.assertFalse((self.root / "v1.6/OmniDocBench.json").exists())

    def test_bad_image_checksum_stops_before_writing_manifest(self):
        from_url = f"{fetch.OMNIDOC_DATA}/resolve/rev16/images/sample%20page.png"
        self.responses[from_url] = b"wrong image", {}
        with patch.object(fetch, "request", side_effect=self.request):
            with self.assertRaisesRegex(ValueError, "image sample page.png SHA-256 mismatch"):
                fetch.fetch_omnidocbench(self.root, self.pins)
        self.assertFalse((self.root / "v1.6/images/sample page.png").exists())
        self.assertFalse((self.root / "v1.6/manifest.json").exists())

    def test_refuses_wrong_ground_truth_page_count(self):
        self.pins["v1.6"]["page_count"] += 1
        with patch.object(fetch, "request", side_effect=self.request):
            with self.assertRaisesRegex(ValueError, "v1.6 ground truth has an unexpected page count"):
                fetch.fetch_omnidocbench(self.root, self.pins)

    def test_paginates_listings_reuses_v16_images_for_v15_and_resumes(self):
        with (patch.object(fetch, "request", side_effect=self.request) as request,
              patch.object(fetch, "fetch_omnidoc_toolkit") as install):
            fetch.fetch_omnidocbench(self.root, self.pins)
            self.assertEqual(install.call_count, 3)
            request.reset_mock()
            fetch.fetch_omnidocbench(self.root, self.pins)
        tree = fetch.OMNIDOC_TREE
        self.assertEqual(request.call_args_list, [
            call(f"{tree}/rev16/images?limit=1000"),
            call(f"{tree}/rev16/images?limit=1000&cursor=page%2B2"),
            call(f"{tree}/rev10/images?limit=1000"),
        ])
        for version in self.pins:
            expected = {"sample page.png": self.image_oid}
            if version == "v1.6":
                expected["another.png"] = self.image_oid
            self.assertEqual(fetch.read_json(self.root / version / "manifest.json"), expected)
        for version in ("v1.6", "v1.0"):
            self.assertEqual((self.root / version / "images/sample page.png").read_bytes(),
                             self.image)
        self.assertEqual((self.root / "v1.6/images/another.png").read_bytes(), self.image)
        self.assertFalse((self.root / "v1.5/images").exists())

    def test_refuses_v15_page_missing_from_v16(self):
        self.add_ground_truth("v1.5", "rev15", ["missing.png"])
        with patch.object(fetch, "request", side_effect=self.request):
            with self.assertRaisesRegex(ValueError, "v1.5 image missing from v1.6"):
                fetch.fetch_omnidocbench(self.root, self.pins)
        self.assertFalse((self.root / "v1.5/manifest.json").exists())

    def test_verified_toolkit_tar_rejects_unsafe_members(self):
        archive = self.root / "source.tar.gz"
        symlink = TarInfo("OmniDocBench-commit/symlink")
        symlink.type = SYMTYPE
        symlink.linkname = "../../escape"
        hardlink = TarInfo("OmniDocBench-commit/hardlink")
        hardlink.type = LNKTYPE
        hardlink.linkname = "/escape"
        for member in (TarInfo("/escape"), TarInfo("OmniDocBench-commit/../../escape"),
                       symlink, hardlink):
            with self.subTest(member=member.name):
                with open_tar(archive, "w:gz") as tar:
                    tar.addfile(member)
                pin = {"toolkit_commit": "commit", "toolkit_sha256": fetch.sha256(archive)}
                with patch.object(fetch.subprocess, "run") as run:
                    with self.assertRaisesRegex(ValueError, "Unsafe OmniDocBench toolkit tar member"):
                        fetch.fetch_omnidoc_toolkit(self.root, "v1.6", pin)
                run.assert_not_called()
                self.assertFalse((self.root / "source").exists())

    def test_installs_pinned_toolkits_in_separate_python310_environments(self):
        archive = BytesIO()
        with open_tar(fileobj=archive, mode="w:gz") as tar:
            tar.addfile(TarInfo("OmniDocBench-commit/pdf_validation.py"))
        payload = archive.getvalue()
        pin = {"toolkit_commit": "commit", "toolkit_sha256": hashlib.sha256(payload).hexdigest()}
        for version, requirements in (("v1.6", ["."]), ("v1.5", ["-r", "requirements.txt"]),
                                      ("v1.0", ["-r", "requirements.txt"])):
            with self.subTest(version=version):
                toolkit = self.root / "toolkit" / version
                venv = toolkit / "venv"
                with (patch.object(fetch, "request", return_value=BytesIO(payload)) as request,
                      patch.object(fetch.subprocess, "run") as run):
                    fetch.fetch_omnidoc_toolkit(toolkit, version, pin)
                request.assert_called_once_with(
                    "https://github.com/opendatalab/OmniDocBench/archive/commit.tar.gz")
                self.assertEqual(run.call_args_list, [
                    call(["python3.10", "-m", "venv", str(venv)], check=True),
                    call([str(venv / "bin/python"), "-m", "pip", "install", *requirements],
                         cwd=toolkit / "source", check=True),
                ])
                self.assertTrue((toolkit / "source/pdf_validation.py").is_file())

    def test_cli_rejects_bench_folder_inside_worktree(self):
        (self.root / ".git").write_text("gitdir: elsewhere\n")
        with (patch.dict(fetch.os.environ, {"OCRDUET_BENCH_DIR": str(self.root / "cache")}),
              patch("sys.argv", ["fetch.py", "omnidocbench"]),
              patch("sys.stderr", new_callable=StringIO) as stderr,
              patch.object(fetch, "request") as request):
            with self.assertRaises(SystemExit) as error:
                fetch.main()
        self.assertEqual(error.exception.code, 1)
        self.assertIn("OCRDUET_BENCH_DIR must be outside the repository", stderr.getvalue())
        request.assert_not_called()
