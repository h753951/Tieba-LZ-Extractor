import unittest

from tieba_extractor.signer import build_sign, with_sign


class SignerTests(unittest.TestCase):
    def test_real_captured_vector(self):
        params = {
            "pn": 1,
            "lz": 0,
            "r": 2,
            "mark_type": 0,
            "back": 0,
            "fr": "",
            "kz": "8535062401",
            "session_request_times": 1,
            "subapp_type": "pc",
            "_client_type": 20,
        }
        self.assertEqual(build_sign(params), "61b8769949bbffbd4f5e3c2f73483e9b")

    def test_lz_one_vector(self):
        params = {
            "pn": 1,
            "lz": 1,
            "r": 2,
            "mark_type": 0,
            "back": 0,
            "fr": "",
            "kz": "8535062401",
            "session_request_times": 1,
            "subapp_type": "pc",
            "_client_type": 20,
        }
        self.assertEqual(build_sign(params), "24d148364a4faa9190849d819817b8f3")

    def test_existing_sign_is_not_signed_twice(self):
        params = {"b": 2, "a": 1, "sign": "old"}
        signed = with_sign(params)
        self.assertNotEqual(signed["sign"], "old")
        self.assertEqual(signed["sign"], build_sign({"a": 1, "b": 2}))


if __name__ == "__main__":
    unittest.main()
