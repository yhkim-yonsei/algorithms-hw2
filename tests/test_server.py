import http.client
import re
import threading
import unittest
from contextlib import closing
from html.parser import HTMLParser
from urllib.parse import urlencode

from src.server import create_server
from src.shortener import URLShortener


class _FormParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self.input_names = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "form":
            self.forms.append(attributes)
        elif tag == "input" and "name" in attributes:
            self.input_names.append(attributes["name"])


class _TablePageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.table_names = set()
        self.buckets = []
        self.current_table = None
        self.current_bucket = None
        self.current_entry = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "data-table" in attributes:
            self.current_table = attributes["data-table"]
            self.table_names.add(self.current_table)

        if "data-bucket-index" in attributes:
            self.current_bucket = {
                "table": self.current_table,
                "index": int(attributes["data-bucket-index"]),
                "state": attributes.get("data-state"),
                "text": "",
                "entries": [],
            }
            self.buckets.append(self.current_bucket)

        if "data-key" in attributes and "data-value" in attributes:
            self.current_entry = {
                "key": attributes["data-key"],
                "value": attributes["data-value"],
                "hash_index": int(attributes["data-hash-index"]),
                "bucket_index": self.current_bucket["index"],
                "text": "",
            }
            self.current_bucket["entries"].append(self.current_entry)

    def handle_data(self, data):
        if self.current_bucket is not None:
            self.current_bucket["text"] += data
        if self.current_entry is not None:
            self.current_entry["text"] += data

    def handle_endtag(self, tag):
        if tag == "li":
            self.current_entry = None


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.shortener = URLShortener()
        self.server = create_server(
            host="127.0.0.1",
            port=0,
            shortener=self.shortener,
        )
        self.server_thread = threading.Thread(
            target=self.server.serve_forever,
            daemon=True,
        )
        self.server_thread.start()
        self.host, self.port = self.server.server_address

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=2)
        self.assertFalse(self.server_thread.is_alive())

    def request(self, method, path, body=None, headers=None):
        with closing(
            http.client.HTTPConnection(
                self.host, self.port, timeout=5
            )
        ) as connection:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            status = response.status
            response_headers = {
                name.lower(): value for name, value in response.getheaders()
            }
            response_body = response.read().decode("utf-8")
        return status, response_headers, response_body

    def test_get_root_displays_url_form_posting_to_shorten(self):
        status, _, body = self.request("GET", "/")
        parser = _FormParser()
        parser.feed(body)

        self.assertEqual(status, 200)
        self.assertTrue(parser.forms)
        self.assertEqual(parser.forms[0].get("action"), "/shorten")
        self.assertEqual(parser.forms[0].get("method", "").lower(), "post")
        self.assertIn("url", parser.input_names)

    def test_post_shorten_displays_and_registers_short_code(self):
        url = "https://example.com/path"
        body = urlencode({"url": url}).encode("ascii")

        status, _, response_body = self.request(
            "POST",
            "/shorten",
            body=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

        self.assertEqual(status, 200)
        code = self.shortener.url_to_code.get(url)
        self.assertIsInstance(code, str)
        self.assertIn(code, response_body)
        self.assertEqual(self.shortener.code_to_url.get(code), url)

    def test_post_shorten_returns_400_for_invalid_url(self):
        body = urlencode({"url": "ftp://example.com/file"}).encode("ascii")

        status, _, _ = self.request(
            "POST",
            "/shorten",
            body=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

        self.assertEqual(status, 400)
        self.assertEqual(self.shortener.url_to_code.size, 0)
        self.assertEqual(self.shortener.code_to_url.size, 0)

    def test_get_registered_code_redirects_to_original_url(self):
        url = "https://example.com/redirect"
        code = self.shortener.shorten(url)

        status, headers, _ = self.request("GET", f"/{code}")

        self.assertEqual(status, 302)
        self.assertEqual(headers.get("location"), url)

    def test_get_unicode_path_redirects_with_ascii_location(self):
        url = "https://example.com/path-😀"
        code = self.shortener.shorten(url)

        status, headers, _ = self.request("GET", f"/{code}")
        location = headers.get("location")

        self.assertEqual(status, 302)
        self.assertIsNotNone(location)
        self.assertTrue(location.isascii())
        self.assertEqual(location, "https://example.com/path-%F0%9F%98%80")
        self.assertEqual(self.shortener.expand(code), url)

    def test_get_unicode_domain_query_and_fragment_use_ascii_uri_encoding(self):
        url = "https://例え.テスト/path%2Fsegment?query=%2F&word=雪#章%20"
        code = self.shortener.shorten(url)

        status, headers, _ = self.request("GET", f"/{code}")
        location = headers.get("location")
        ascii_domain = "例え.テスト".encode("idna").decode("ascii")

        self.assertEqual(status, 302)
        self.assertIsNotNone(location)
        self.assertTrue(location.isascii())
        self.assertEqual(
            location,
            f"https://{ascii_domain}/path%2Fsegment"
            "?query=%2F&word=%E9%9B%AA#%E7%AB%A0%20",
        )
        self.assertEqual(self.shortener.expand(code), url)

    def test_get_invalid_code_returns_404(self):
        status, _, _ = self.request("GET", "/invalid!")

        self.assertEqual(status, 404)

    def test_get_unregistered_valid_code_returns_404(self):
        status, _, _ = self.request("GET", "/zzzz")

        self.assertEqual(status, 404)

    def test_get_table_displays_buckets_chains_and_horner_calculations(self):
        forward_table = self.shortener.url_to_code
        first_url = None
        second_url = None
        collision_index = None
        urls_by_index = {}

        for suffix in range(forward_table.capacity + 1):
            url = f"https://example.com/collision/{suffix}"
            index = forward_table._index(url)
            if index in urls_by_index:
                first_url = urls_by_index[index]
                second_url = url
                collision_index = index
                break
            urls_by_index[index] = url

        self.assertIsNotNone(first_url)
        self.assertIsNotNone(second_url)
        first_code = self.shortener.shorten(first_url)
        second_code = self.shortener.shorten(second_url)

        status, _, body = self.request("GET", "/table")
        parser = _TablePageParser()
        parser.feed(body)

        self.assertEqual(status, 200)
        self.assertEqual(
            parser.table_names,
            {"url_to_code", "code_to_url"},
        )

        expected_entries = (
            (
                "url_to_code",
                forward_table,
                ((first_url, first_code), (second_url, second_code)),
            ),
            (
                "code_to_url",
                self.shortener.code_to_url,
                ((first_code, first_url), (second_code, second_url)),
            ),
        )

        for table_name, table, inserted_entries in expected_entries:
            with self.subTest(table=table_name):
                buckets = [
                    bucket
                    for bucket in parser.buckets
                    if bucket["table"] == table_name
                ]
                self.assertEqual(len(buckets), table.capacity)
                self.assertEqual(
                    {bucket["index"] for bucket in buckets},
                    set(range(table.capacity)),
                )
                self.assertIn("empty", {bucket["state"] for bucket in buckets})

                expected_chains = {}
                for key, value in inserted_entries:
                    index = table._index(key)
                    expected_chains.setdefault(index, []).insert(0, (key, value))

                for bucket in buckets:
                    with self.subTest(bucket=bucket["index"]):
                        self.assertRegex(
                            bucket["text"],
                            rf"\bbucket\s+{bucket['index']}\b",
                        )
                        if bucket["state"] == "empty":
                            self.assertIn("empty", bucket["text"].lower())

                        actual_chain = [
                            (entry["key"], entry["value"])
                            for entry in bucket["entries"]
                        ]
                        self.assertEqual(
                            actual_chain,
                            expected_chains.get(bucket["index"], []),
                        )

                        for entry in bucket["entries"]:
                            self.assertEqual(
                                entry["bucket_index"], bucket["index"]
                            )
                            self.assertEqual(
                                entry["hash_index"],
                                self.horner_index(entry["key"], table.capacity),
                            )
                            self.assertIn(entry["key"], entry["text"])
                            self.assertIn(entry["value"], entry["text"])
                            self.assertIn("31", entry["text"])
                            self.assertIn("ord(", entry["text"])
                            self.assertIn(
                                str(entry["hash_index"]), entry["text"]
                            )

        collision_bucket = next(
            bucket
            for bucket in parser.buckets
            if bucket["table"] == "url_to_code"
            and bucket["index"] == collision_index
        )
        self.assertEqual(collision_bucket["state"], "collision")
        self.assertIn("collision", collision_bucket["text"].lower())
        self.assertEqual(
            [entry["key"] for entry in collision_bucket["entries"]],
            [second_url, first_url],
        )

    @staticmethod
    def horner_index(key, capacity):
        value = 0
        for character in key:
            value = (31 * value + ord(character)) % capacity
        return value


if __name__ == "__main__":
    unittest.main()
