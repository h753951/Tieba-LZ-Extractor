import unittest

from tieba_extractor.http_client import _clean_cookie, _split_curl_output


class HttpParsingTests(unittest.TestCase):
    def test_split_binary_body_with_newlines(self):
        output = b"\x89PNG\r\nbody\nline2\n200\nimage/png"
        body, status, content_type = _split_curl_output(output)
        self.assertEqual(body, b"\x89PNG\r\nbody\nline2")
        self.assertEqual(status, 200)
        self.assertEqual(content_type, "image/png")

    def test_split_empty_body(self):
        body, status, content_type = _split_curl_output(b"\n200\napplication/json")
        self.assertEqual(body, b"")
        self.assertEqual(status, 200)

    def test_clean_cookie(self):
        self.assertEqual(_clean_cookie("a=1\r\nb=2\n"), "a=1 b=2")


if __name__ == "__main__":
    unittest.main()
