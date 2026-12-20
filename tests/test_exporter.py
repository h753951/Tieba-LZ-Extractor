import json
import tempfile
import unittest
from pathlib import Path

from tieba_extractor.exporter import Exporter
from tieba_extractor.http_client import BaseHttpClient, HttpResponse
from tieba_extractor.parser import parse_thread_pages


FIXTURES = Path(__file__).parent / "fixtures"

JPEG = b"\xff\xd8\xff\xe0" + b"j" * 80
PNG = b"\x89PNG\r\n\x1a\n" + b"p" * 80
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"w" * 80


def build_thread():
    pages = [
        json.loads((FIXTURES / "thread_page1.json").read_text(encoding="utf-8")),
        json.loads((FIXTURES / "thread_page2.json").read_text(encoding="utf-8")),
    ]
    return parse_thread_pages(pages, fallback_tid="999000111")


class FakeImageClient(BaseHttpClient):
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.urls = []

    def post_form(self, url, data, headers=None):
        raise AssertionError("not used")

    def get_bytes(self, url, headers=None):
        self.urls.append(url)
        if self.fail:
            return HttpResponse(404, b"not found", "text/plain")
        if "b.png" in url:
            return HttpResponse(200, PNG, "image/png")
        if "c.webp" in url:
            return HttpResponse(200, WEBP, "image/webp")
        return HttpResponse(200, JPEG, "image/jpeg")


class ExporterTests(unittest.TestCase):
    def test_download_and_render(self):
        thread = build_thread()
        client = FakeImageClient()
        with tempfile.TemporaryDirectory() as tmp:
            result = Exporter(client, image_delay=0).export(thread, Path(tmp))
            output = Path(tmp)
            self.assertEqual(result.image_count, 4)
            self.assertEqual(result.downloaded_count, 4)
            self.assertEqual(result.failed_count, 0)
            self.assertEqual(
                [path.name for path in sorted((output / "images").iterdir())],
                ["001.jpg", "002.png", "003.webp", "004.jpg"],
            )

            markdown = result.markdown_path.read_text(encoding="utf-8")
            self.assertLess(markdown.index("第一段"), markdown.index("图片 001"))
            self.assertLess(markdown.index("图片 001"), markdown.index("图片之后的文字"))
            self.assertLess(markdown.index("图片 001"), markdown.index("图片 002"))
            self.assertLess(markdown.index("图片 002"), markdown.index("图片 003"))
            self.assertLess(markdown.index("图片 003"), markdown.index("图片 004"))
            self.assertIn("(images/001.jpg)", markdown)
            self.assertIn("第 7 楼", markdown)
            self.assertNotIn("路人的回复", markdown)

            html = result.html_path.read_text(encoding="utf-8")
            self.assertIn('src="images/001.jpg"', html)
            self.assertIn("只看楼主", html)

            metadata = json.loads(result.metadata_path.read_text(encoding="utf-8"))
            self.assertTrue(metadata["only_original_poster"])
            self.assertEqual(metadata["stats"]["posts"], 4)
            self.assertEqual(metadata["stats"]["images"], 4)
            self.assertEqual(metadata["stats"]["images_downloaded"], 4)
            self.assertEqual(len(metadata["images"]), 4)
            self.assertEqual(metadata["images"][1]["filename"], "images/002.png")
            self.assertFalse(metadata["images"][1]["skipped"])

    def test_no_images_keeps_remote_links(self):
        thread = build_thread()
        client = FakeImageClient()
        with tempfile.TemporaryDirectory() as tmp:
            result = Exporter(client, image_delay=0).export(thread, Path(tmp), download_images=False)
            self.assertFalse((Path(tmp) / "images").exists())
            self.assertEqual(result.downloaded_count, 0)
            markdown = result.markdown_path.read_text(encoding="utf-8")
            self.assertIn("a.jpg", markdown)
            self.assertNotIn("下载失败", markdown)
            metadata = json.loads(result.metadata_path.read_text(encoding="utf-8"))
            self.assertTrue(metadata["images"][0]["skipped"])
            self.assertEqual(client.urls, [])

    def test_alternate_image_url_is_used(self):
        class FallbackClient(FakeImageClient):
            def get_bytes(self, url, headers=None):
                if "pic/item" in url:
                    return HttpResponse(403, b"forbidden", "text/plain")
                return super().get_bytes(url, headers=headers)

        thread = build_thread()
        with tempfile.TemporaryDirectory() as tmp:
            result = Exporter(FallbackClient(), image_delay=0).export(thread, Path(tmp))
            self.assertEqual(result.downloaded_count, 1)
            self.assertEqual(result.failed_count, 3)
            self.assertTrue((Path(tmp) / "images" / "001.jpg").exists())
            metadata = json.loads(result.metadata_path.read_text(encoding="utf-8"))
            self.assertTrue(metadata["images"][0]["downloaded"])

    def test_download_failure_keeps_link(self):
        thread = build_thread()
        with tempfile.TemporaryDirectory() as tmp:
            result = Exporter(FakeImageClient(fail=True), image_delay=0).export(thread, Path(tmp))
            self.assertEqual(result.downloaded_count, 0)
            self.assertEqual(result.failed_count, 4)
            markdown = result.markdown_path.read_text(encoding="utf-8")
            self.assertIn("下载失败", markdown)
            metadata = json.loads(result.metadata_path.read_text(encoding="utf-8"))
            self.assertTrue(metadata["images"][0]["error"])

    def test_zip(self):
        thread = build_thread()
        with tempfile.TemporaryDirectory() as tmp:
            result = Exporter(FakeImageClient(), image_delay=0).export(
                thread, Path(tmp) / "out", make_zip=True
            )
            self.assertIsNotNone(result.zip_path)
            self.assertTrue(result.zip_path.exists())
            self.assertGreater(result.zip_path.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
