"""In-memory URL shortening backed by custom hash tables."""

from __future__ import annotations

import unicodedata
from urllib.parse import urlsplit

from src.base62 import decode, encode
from src.hash_table import HashTable


class URLShortener:
    """Shorten validated HTTP(S) URLs and expand their Base62 codes."""

    def __init__(self) -> None:
        self.url_to_code = HashTable()
        self.code_to_url = HashTable()
        self.next_id = 1

    def shorten(self, url: str) -> str:
        """Return a stable Base62 code for a valid URL."""
        if not _is_valid_url(url):
            raise ValueError("invalid URL")

        existing_code = self.url_to_code.get(url)
        if existing_code is not None:
            return existing_code

        code = encode(self.next_id)
        self.url_to_code.put(url, code)
        self.code_to_url.put(code, url)
        self.next_id += 1
        return code

    def expand(self, code: str) -> str | None:
        """Return the original URL, or None for a valid but unknown code."""
        if not isinstance(code, str):
            raise ValueError("invalid Base62 code")
        decode(code)
        return self.code_to_url.get(code)


def _is_valid_url(url: object) -> bool:
    if not isinstance(url, str) or not url or len(url) > 2048:
        return False
    if any(character.isspace() or unicodedata.category(character) == "Cc"
           for character in url):
        return False

    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            return False
        port = parsed.port
    except ValueError:
        return False

    if parsed.netloc.endswith(":"):
        return False
    return port is None or 1 <= port <= 65535
