import json
import unittest
from pathlib import Path

from tieba_extractor.parser import ParseError, parse_thread_pages


FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.pages = [load("thread_page1.json"), load("thread_page2.json")]
        self.thread = parse_thread_pages(self.pages, fallback_tid="999000111")

    def test_metadata(self):
        self.assertEqual(self.thread.tid, "999000111")
        self.assertEqual(self.thread.title, "测试帖：图文顺序与只看楼主")
        self.assertEqual(self.thread.forum_name, "测试吧")
        self.assertEqual(self.thread.author_name, "楼主大人")
        self.assertEqual(self.thread.author_id, 100)
        self.assertEqual(self.thread.total_pages, 2)
        self.assertEqual(self.thread.fetched_pages, 2)

    def test_only_original_poster(self):
        self.assertEqual([post.floor for post in self.thread.posts], [1, 2, 4, 7])
        self.assertTrue(all(post.author_id == 100 for post in self.thread.posts))
        self.assertNotIn("路人的回复", "".join(post.plain_text for post in self.thread.posts))

    def test_text_and_image_order(self):
        kinds = [block.kind for block in self.thread.posts[0].blocks]
        self.assertEqual(kinds, ["text", "image", "text", "link"])

    def test_image_candidates_and_count(self):
        images = [block for post in self.thread.posts for block in post.blocks if block.is_image]
        self.assertEqual(len(images), 4)
        self.assertTrue(images[0].image_urls[0].endswith("a.jpg?tbpicau=test"))
        self.assertEqual(len(images[0].image_urls), 2)
        self.assertTrue(images[0].image_urls[1].endswith("a.jpg?tbpicau=test"))
        self.assertEqual(images[1].primary_image_url.split("?")[0].rsplit("/", 1)[-1], "b.png")
        self.assertEqual(images[2].primary_image_url.split("?")[0].rsplit("/", 1)[-1], "c.webp")
        self.assertEqual(images[3].primary_image_url.split("?")[0].rsplit("/", 1)[-1], "d.jpg")

    def test_link_and_paragraphs(self):
        first = self.thread.posts[0]
        link = [block for block in first.blocks if block.kind == "link"][0]
        self.assertEqual(link.text, "示例链接")
        self.assertEqual(link.href, "https://example.com/a?b=1")
        self.assertIn("第二行保持原样", first.plain_text)

    def test_missing_first_floor_falls_back_to_post_author(self):
        payload = load("thread_page1.json")
        payload.pop("first_floor")
        payload["post_list"] = [payload["post_list"][0]]
        payload["thread"].pop("author", None)
        thread = parse_thread_pages([payload], fallback_tid="999000111")
        self.assertEqual(thread.author_id, 100)
        self.assertEqual([post.floor for post in thread.posts], [2])

    def test_error_payload(self):
        payload = {"error_code": 110001, "error_msg": "未知错误"}
        with self.assertRaises(ParseError) as ctx:
            parse_thread_pages([payload])
        self.assertIn("110001", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
