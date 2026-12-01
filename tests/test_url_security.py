from __future__ import annotations

import socket
import unittest
from unittest.mock import Mock, patch

from game_collection.url_security import UrlSecurityError, final_http_url, http_request, read_public_csv, validate_http_url


class UrlSecurityTests(unittest.TestCase):
    def test_rejects_non_http_schemes(self) -> None:
        for url in ("file:///etc/passwd", "ftp://example.test/file.csv", "/tmp/file.csv", "//example.test/file.csv"):
            with self.subTest(url=url):
                with self.assertRaises(UrlSecurityError):
                    validate_http_url(url)

    def test_rejects_unexpected_hosts(self) -> None:
        with self.assertRaises(UrlSecurityError):
            validate_http_url("https://evil.example/source.csv", allowed_hosts={"example.test"})

    def test_allows_expected_https_host(self) -> None:
        self.assertEqual(
            validate_http_url("https://example.test/source.csv", allowed_hosts={"example.test"}),
            "https://example.test/source.csv",
        )

    def test_public_csv_connects_only_to_the_validated_address(self) -> None:
        address = ("8.8.8.8", 8080)
        resolved = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", address)]
        with (
            patch("socket.getaddrinfo", return_value=resolved) as resolve,
            patch("socket.create_connection", side_effect=OSError("connection stopped")) as connect,
            self.assertRaises(OSError),
        ):
            read_public_csv("http://example.test:8080/source.csv", headers={}, timeout=3)

        resolve.assert_called_once_with("example.test", 8080)
        self.assertEqual(connect.call_args.args[0], address)

    def test_rejects_redirect_to_non_http_scheme(self) -> None:
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        response.geturl.return_value = "file:///etc/passwd"
        response.read.return_value = b"secret"

        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(UrlSecurityError):
                http_request("https://example.test/source.csv")

    def test_rejects_head_redirect_to_unexpected_host(self) -> None:
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        response.geturl.return_value = "https://evil.example/game/example"

        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(UrlSecurityError):
                final_http_url("https://example.test/search", allowed_hosts={"example.test"})


if __name__ == "__main__":
    unittest.main()
