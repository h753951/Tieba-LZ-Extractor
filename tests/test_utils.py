import unittest

from tieba_extractor.utils import (
    format_datetime,
    guess_extension_from_url,
    guess_image_extension,
    looks_like_image,
    safe_filename,
    timestamp_to_datetime,
)


class UtilsTests(unittest.TestCase):
    def test_safe_filename(self):
        self.assertEqual(safe_filename('标题:包含/非法\\字符?*"<>|'), "标题_包含_非法_字符______")
        self.assertEqual(safe_filename("   "), "tieba_thread")
        self.assertEqual(safe_filename("CON"), "_CON")
        self.assertLessEqual(len(safe_filename("长" * 200, max_length=20)), 20)

    def test_image_extension(self):
        self.assertEqual(guess_image_extension(b"\xff\xd8\xff\xe0" + b"0" * 40, "x.webp"), ".jpg")
        self.assertEqual(guess_image_extension(b"\x89PNG\r\n\x1a\n" + b"0" * 40, "x.jpg"), ".png")
        self.assertEqual(guess_image_extension(b"GIF89a" + b"0" * 40, "x"), ".gif")
        self.assertEqual(
            guess_image_extension(b"RIFF" + b"\x00" * 4 + b"WEBP" + b"0" * 40, "x.jpg"), ".webp"
        )
        self.assertEqual(guess_extension_from_url("https://a/b/c.JPEG?x=1"), ".jpg")
        self.assertEqual(guess_extension_from_url("https://a/b/c"), ".jpg")

    def test_looks_like_image(self):
        self.assertTrue(looks_like_image(b"\xff\xd8\xff\xe0" + b"0" * 40))
        self.assertFalse(looks_like_image(b"<html>not an image</html>" + b"0" * 40))
        self.assertFalse(looks_like_image(b"short"))

    def test_timestamp(self):
        self.assertIsNone(timestamp_to_datetime(0))
        self.assertIsNone(timestamp_to_datetime("x"))
        value = timestamp_to_datetime(1691118593)
        self.assertEqual(value.year, 2023)
        self.assertIn("2023-08-04", format_datetime(value))


if __name__ == "__main__":
    unittest.main()
