"""HTTP server for the in-memory URL shortener."""

from __future__ import annotations

import argparse
import html
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit, urlunsplit

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from src.shortener import URLShortener


def _ascii_uri(url: str) -> str:
    if url.isascii():
        return url

    parts = urlsplit(url)
    userinfo, separator, host_port = parts.netloc.rpartition("@")
    if host_port.startswith("["):
        if not host_port.isascii():
            host_port = quote(host_port, safe="[]:%")
    else:
        host, port_separator, port = host_port.rpartition(":")
        if port_separator:
            port_suffix = f"{port_separator}{port}"
        else:
            host = host_port
            port_suffix = ""
        if not host.isascii():
            host = host.encode("idna").decode("ascii")
        host_port = f"{host}{port_suffix}"

    if not userinfo.isascii():
        userinfo = quote(userinfo, safe="!$&'()*+,;=:%-._~")
    netloc = f"{userinfo}{separator}{host_port}"

    safe_component = "/?:@!$&'()*+,;=%#[]-._~"
    path = quote(parts.path, safe=safe_component)
    query = quote(parts.query, safe=safe_component)
    fragment = quote(parts.fragment, safe=safe_component)
    scheme_end = url.find(":")
    scheme = url[:scheme_end] if scheme_end >= 0 else parts.scheme
    ascii_url = urlunsplit((scheme, netloc, path, query, fragment))

    before_fragment, fragment_separator, _ = url.partition("#")
    if "?" in before_fragment and not parts.query:
        before, separator, suffix = ascii_url.partition("#")
        ascii_url = f"{before}?{separator}{suffix}"
    if fragment_separator and not parts.fragment:
        ascii_url += "#"
    return ascii_url


def create_server(host: str, port: int, shortener: URLShortener) -> HTTPServer:
    """Create an HTTP server that serves the provided URL shortener."""

    class RequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            try:
                path = urlsplit(self.path).path
            except ValueError:
                self._send_error(404, "Not found")
                return

            if path == "/":
                self._send_html(200, self._root_page())
            elif path == "/table":
                self._send_html(200, self._table_page(shortener))
            elif path.startswith("/") and "/" not in path[1:]:
                self._redirect(path[1:], shortener)
            else:
                self._send_error(404, "Not found")

        def do_POST(self) -> None:
            try:
                path = urlsplit(self.path).path
            except ValueError:
                self._send_error(404, "Not found")
                return

            if path != "/shorten":
                self._send_error(404, "Not found")
                return

            content_length = self.headers.get("Content-Length", "0")
            try:
                body_length = int(content_length)
                if body_length < 0:
                    raise ValueError
                form_data = self.rfile.read(body_length).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                self._send_error(400, "Invalid URL")
                return

            fields = parse_qs(form_data, keep_blank_values=True)
            url = fields.get("url", [""])[0]
            try:
                code = shortener.shorten(url)
            except ValueError:
                self._send_error(400, "Invalid URL")
                return

            escaped_code = html.escape(code, quote=True)
            escaped_url = html.escape(url, quote=True)
            request_host = self.headers.get("Host", "localhost")
            short_url = f"http://{request_host}/{code}"
            escaped_short_url = html.escape(short_url, quote=True)
            page = (
                "<!doctype html><html lang=\"en\"><head>"
                "<meta charset=\"utf-8\"><meta name=\"viewport\" "
                "content=\"width=device-width, initial-scale=1\">"
                "<title>Shortened URL</title></head><body>"
                "<h1>Shortened URL</h1>"
                f"<p>Original URL: <code>{escaped_url}</code></p>"
                f"<p>Code: <code>{escaped_code}</code></p>"
                f"<p><a href=\"/{escaped_code}\">{escaped_short_url}</a></p>"
                "<p><a href=\"/\">Shorten another URL</a></p>"
                "</body></html>"
            )
            self._send_html(200, page)

        def _send_html(self, status: int, page: str) -> None:
            body = page.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_error(self, status: int, message: str) -> None:
            escaped_message = html.escape(message, quote=True)
            page = (
                "<!doctype html><html lang=\"en\"><head>"
                "<meta charset=\"utf-8\"><title>Error</title>"
                "</head><body>"
                f"<h1>{status}</h1><p>{escaped_message}</p>"
                "<p><a href=\"/\">Return home</a></p>"
                "</body></html>"
            )
            self._send_html(status, page)

        def _root_page(self) -> str:
            return (
                "<!doctype html><html lang=\"en\"><head>"
                "<meta charset=\"utf-8\"><meta name=\"viewport\" "
                "content=\"width=device-width, initial-scale=1\">"
                "<title>URL Shortener</title></head><body>"
                "<h1>URL Shortener</h1>"
                "<form action=\"/shorten\" method=\"post\">"
                "<label for=\"url\">URL</label>"
                "<input id=\"url\" name=\"url\" type=\"url\" required>"
                "<button type=\"submit\">Shorten</button>"
                "</form></body></html>"
            )

        def _redirect(self, code: str, url_shortener: URLShortener) -> None:
            try:
                original_url = url_shortener.expand(code)
            except ValueError:
                self._send_error(404, "Code not found")
                return

            if original_url is None:
                self._send_error(404, "Code not found")
                return

            self.send_response(302)
            self.send_header("Location", _ascii_uri(original_url))
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _table_page(self, url_shortener: URLShortener) -> str:
            tables = (
                ("url_to_code", url_shortener.url_to_code, "URL to code"),
                ("code_to_url", url_shortener.code_to_url, "Code to URL"),
            )
            sections = [
                "<!doctype html><html lang=\"en\"><head>"
                "<meta charset=\"utf-8\"><meta name=\"viewport\" "
                "content=\"width=device-width, initial-scale=1\">"
                "<title>Hash tables</title></head><body>"
                "<h1>Hash tables</h1>"
            ]

            for table_name, table, title in tables:
                sections.append(
                    f"<section data-table=\"{table_name}\">"
                    f"<h2>{title}</h2><ul>"
                )
                for bucket_index, head in enumerate(table._buckets):
                    chain = []
                    node = head
                    while node is not None:
                        chain.append(node)
                        node = node.next

                    if not chain:
                        state = "empty"
                    elif len(chain) > 1:
                        state = "collision"
                    else:
                        state = "occupied"

                    sections.append(
                        f"<li data-bucket-index=\"{bucket_index}\" "
                        f"data-state=\"{state}\">"
                        f"<strong>bucket {bucket_index}</strong>: {state}"
                    )
                    if chain:
                        sections.append("<ul>")
                        for entry in chain:
                            key = str(entry.key)
                            value = str(entry.value)
                            escaped_key = html.escape(key, quote=True)
                            escaped_value = html.escape(value, quote=True)
                            hash_index = table._index(key)
                            sections.append(
                                f"<li data-key=\"{escaped_key}\" "
                                f"data-value=\"{escaped_value}\" "
                                f"data-hash-index=\"{hash_index}\">"
                                f"<code>{escaped_key}</code> = "
                                f"<code>{escaped_value}</code>"
                                "<p>Horner hash (R=31): "
                                f"{self._horner_steps(key, table.capacity)}"
                                f"; final bucket index = {hash_index}</p>"
                                "</li>"
                            )
                        sections.append("</ul>")
                    sections.append("</li>")
                sections.append("</ul></section>")

            sections.append(
                "<p><a href=\"/\">Return home</a></p></body></html>"
            )
            return "".join(sections)

        @staticmethod
        def _horner_steps(key: str, capacity: int) -> str:
            value = 0
            steps = []
            for character in key:
                next_value = (31 * value + ord(character)) % capacity
                escaped_character = html.escape(repr(character), quote=True)
                steps.append(
                    f"h = (31 * {value} + ord({escaped_character})) "
                    f"mod {capacity} = {next_value}"
                )
                value = next_value
            if not steps:
                return "h = 0 (empty key)"
            return "; ".join(steps)

    return HTTPServer((host, port), RequestHandler)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the URL shortener server.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    server = create_server(
        host="0.0.0.0",
        port=args.port,
        shortener=URLShortener(),
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
