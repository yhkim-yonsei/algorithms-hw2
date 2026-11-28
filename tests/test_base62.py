import unittest

from src.base62 import decode, encode


class Base62Tests(unittest.TestCase):
    def test_encode_zero(self):
        self.assertEqual(encode(0), "0")

    def test_encode_digit_order(self):
        self.assertEqual(encode(61), "Z")
        self.assertEqual(encode(62), "10")

    def test_round_trip(self):
        for number in (1, 35, 36, 61, 62, 3843, 10**100):
            with self.subTest(number=number):
                self.assertEqual(decode(encode(number)), number)

    def test_decode_leading_zeroes(self):
        self.assertEqual(decode("00a"), 10)

    def test_encode_rejects_negative_values(self):
        with self.assertRaises(ValueError):
            encode(-1)

    def test_encode_rejects_non_integers(self):
        with self.assertRaises(TypeError):
            encode(1.5)

    def test_decode_rejects_empty_string(self):
        with self.assertRaises(ValueError):
            decode("")

    def test_decode_rejects_invalid_characters(self):
        for value in ("a!", "é", " "):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    decode(value)

    def test_decode_rejects_non_strings(self):
        with self.assertRaises(TypeError):
            decode(12)


if __name__ == "__main__":
    unittest.main()
