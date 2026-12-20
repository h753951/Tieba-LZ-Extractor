import unittest

from tieba_extractor.urls import InvalidTiebaURL, canonical_lz_url, canonical_thread_url, parse_tid


class UrlTests(unittest.TestCase):
    def test_parse_common_links(self):
        cases = {
            "https://tieba.baidu.com/p/8535062401": "8535062401",
            "http://tieba.baidu.com/p/8535062401?pn=2&see_lz=1": "8535062401",
            "https://tieba.baidu.com/p/8535062401?pid=123#123": "8535062401",
            "https://tieba.baidu.com/mo/q/m?tid=8535062401": "8535062401",
            "tieba.baidu.com/p/8535062401": "8535062401",
            "8535062401": "8535062401",
            "快来看这个帖子 https://tieba.baidu.com/p/8535062401?share=9105 很有意思": "8535062401",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_tid(value), expected)

    def test_reject_invalid(self):
        for value in ("", "   ", "https://example.com/p/123456", "abc"):
            with self.subTest(value=value):
                with self.assertRaises(InvalidTiebaURL):
                    parse_tid(value)

    def test_canonical_urls(self):
        self.assertEqual(canonical_thread_url("123"), "https://tieba.baidu.com/p/123")
        self.assertEqual(canonical_lz_url("123"), "https://tieba.baidu.com/p/123?see_lz=1")


if __name__ == "__main__":
    unittest.main()
