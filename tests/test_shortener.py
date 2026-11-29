import unittest

from src.shortener import URLShortener


class URLShortenerTests(unittest.TestCase):
    def test_shorten_accepts_http_and_https_urls(self):
        shortener = URLShortener()

        http_code = shortener.shorten("http://example.com/path")
        https_code = shortener.shorten("https://example.com/path")

        self.assertEqual(http_code, "1")
        self.assertEqual(https_code, "2")

    def test_shorten_rejects_invalid_urls(self):
        invalid_urls = (
            "",
            "example.com",
            "ftp://example.com/path",
            "http:///path",
            "http://example.com/a b",
            "http://example.com/\n",
            "http://example.com/\x00",
        )

        for url in invalid_urls:
            with self.subTest(url=url):
                shortener = URLShortener()
                with self.assertRaises(ValueError):
                    shortener.shorten(url)
                self.assertEqual(shortener.url_to_code.size, 0)
                self.assertEqual(shortener.code_to_url.size, 0)

    def test_shorten_rejects_leading_and_trailing_whitespace(self):
        invalid_urls = (
            " http://example.com/path",
            "http://example.com/path ",
        )

        for url in invalid_urls:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    URLShortener().shorten(url)

    def test_shorten_accepts_query_and_fragment(self):
        shortener = URLShortener()
        url = "https://example.com/search?q=algorithm#results"

        code = shortener.shorten(url)

        self.assertEqual(shortener.expand(code), url)

    def test_different_query_strings_receive_distinct_codes(self):
        shortener = URLShortener()

        first_code = shortener.shorten("https://example.com/search?q=first")
        second_code = shortener.shorten("https://example.com/search?q=second")

        self.assertNotEqual(first_code, second_code)

    def test_shorten_accepts_numeric_port(self):
        shortener = URLShortener()
        url = "http://example.com:8080/path"

        code = shortener.shorten(url)

        self.assertEqual(shortener.expand(code), url)

    def test_shorten_accepts_url_of_length_2048(self):
        prefix = "http://a.co/"
        url = prefix + "a" * (2048 - len(prefix))
        shortener = URLShortener()

        code = shortener.shorten(url)

        self.assertEqual(len(url), 2048)
        self.assertEqual(shortener.expand(code), url)

    def test_shorten_rejects_url_of_length_2049(self):
        prefix = "http://a.co/"
        url = prefix + "a" * (2049 - len(prefix))
        shortener = URLShortener()

        self.assertEqual(len(url), 2049)
        with self.assertRaises(ValueError):
            shortener.shorten(url)

    def test_shorten_rejects_invalid_ports(self):
        invalid_urls = (
            "http://example.com:abc/",
            "http://example.com:0/",
            "http://example.com:65536/",
        )

        for url in invalid_urls:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    URLShortener().shorten(url)

    def test_duplicate_url_reuses_code_without_advancing_id_or_counts(self):
        shortener = URLShortener()
        url = "https://example.com/path"

        first_code = shortener.shorten(url)
        url_count = shortener.url_to_code.size
        code_count = shortener.code_to_url.size
        repeated_code = shortener.shorten(url)

        self.assertEqual(first_code, "1")
        self.assertEqual(repeated_code, first_code)
        self.assertEqual(shortener.url_to_code.size, url_count)
        self.assertEqual(shortener.code_to_url.size, code_count)
        self.assertEqual(shortener.shorten("https://example.com/other"), "2")

    def test_distinct_urls_receive_distinct_codes(self):
        shortener = URLShortener()

        first_code = shortener.shorten("https://example.com/one")
        second_code = shortener.shorten("https://example.com/two")

        self.assertNotEqual(first_code, second_code)

    def test_url_and_code_lookup(self):
        shortener = URLShortener()
        url = "https://example.com/path"

        code = shortener.shorten(url)

        self.assertEqual(shortener.url_to_code.get(url), code)
        self.assertEqual(shortener.code_to_url.get(code), url)
        self.assertEqual(shortener.expand(code), url)

    def test_expand_returns_none_for_unregistered_valid_code(self):
        shortener = URLShortener()

        self.assertIsNone(shortener.expand("zzzz"))

    def test_expand_rejects_invalid_code(self):
        shortener = URLShortener()

        with self.assertRaises(ValueError):
            shortener.expand("invalid!")

    def test_bidirectional_tables_have_equal_counts_and_matching_entries(self):
        shortener = URLShortener()
        urls = (
            "http://example.com/one",
            "https://example.com/two",
        )
        entries = [(url, shortener.shorten(url)) for url in urls]

        self.assertEqual(shortener.url_to_code.size, len(urls))
        self.assertEqual(shortener.code_to_url.size, len(urls))
        for url, code in entries:
            with self.subTest(url=url, code=code):
                self.assertEqual(shortener.url_to_code.get(url), code)
                self.assertEqual(shortener.code_to_url.get(code), url)


if __name__ == "__main__":
    unittest.main()
