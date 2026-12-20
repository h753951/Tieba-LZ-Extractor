import json
import unittest
from pathlib import Path

from tieba_extractor.api import TiebaAPI, TiebaAPIError
from tieba_extractor.http_client import BaseHttpClient, HttpResponse


FIXTURES = Path(__file__).parent / "fixtures"


class FakeClient(BaseHttpClient):
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def post_form(self, url, data, headers=None):
        self.calls.append((url, dict(data), dict(headers or {})))
        pn = int(data["pn"])
        return HttpResponse(200, json.dumps(self.pages[pn - 1]).encode("utf-8"), "application/json")

    def get_bytes(self, url, headers=None):
        raise AssertionError("not used")


class ApiTests(unittest.TestCase):
    def load_pages(self):
        return [
            json.loads((FIXTURES / "thread_page1.json").read_text(encoding="utf-8")),
            json.loads((FIXTURES / "thread_page2.json").read_text(encoding="utf-8")),
        ]

    def test_fetch_two_pages_and_lz_flag(self):
        client = FakeClient(self.load_pages())
        api = TiebaAPI(client, delay=0)
        pages = api.fetch_thread("999000111")
        self.assertEqual(len(pages), 2)
        self.assertEqual(len(client.calls), 2)
        for _, data, _ in client.calls:
            self.assertEqual(data["lz"], 1)
            self.assertEqual(data["kz"], "999000111")
            self.assertIn("sign", data)
        self.assertEqual(client.calls[0][1]["pn"], 1)
        self.assertEqual(client.calls[1][1]["pn"], 2)

    def test_api_error_raises(self):
        client = FakeClient([{"error_code": 110001, "error_msg": "未知错误"}])
        api = TiebaAPI(client, delay=0)
        with self.assertRaises(TiebaAPIError) as ctx:
            api.fetch_thread("999000111")
        self.assertEqual(ctx.exception.code, 110001)

    def test_html_response_raises(self):
        class HtmlClient(BaseHttpClient):
            def post_form(self, url, data, headers=None):
                return HttpResponse(200, b"<html>security</html>", "text/html")

            def get_bytes(self, url, headers=None):
                raise AssertionError

        with self.assertRaises(TiebaAPIError):
            TiebaAPI(HtmlClient(), delay=0).fetch_thread("999000111")


if __name__ == "__main__":
    unittest.main()
