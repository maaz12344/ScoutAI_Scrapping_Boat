"""Security tests for SSRF, unsafe schemes, credentials, and private/metadata IPs."""

from __future__ import annotations

import unittest

from app.scrapers.url_validator import SSRFBlockedError, URLSecurityValidator


class TestURLSecurityValidator(unittest.TestCase):
    def setUp(self) -> None:
        self.public_validator = URLSecurityValidator(
            dns_resolver=lambda host, _port: (
                ["93.184.216.34"]
                if host == "example.com"
                else ["127.0.0.1"]
                if host == "rebind.test"
                else ["169.254.169.254"]
                if host == "meta.test"
                else ["10.0.0.5"]
            )
        )

    def test_allows_public_https_and_http_urls(self) -> None:
        self.assertEqual(
            self.public_validator.validate("https://example.com/articles/ai"),
            "https://example.com/articles/ai",
        )
        self.assertEqual(
            self.public_validator.validate("http://example.com"),
            "http://example.com",
        )

    def test_blocks_unsafe_schemes_and_credentials(self) -> None:
        for bad_url in (
            "",
            "file:///etc/passwd",
            "ftp://example.com/file",
            "javascript:alert(1)",
            "https://user:pass@example.com/secret",
        ):
            with self.subTest(bad_url=bad_url):
                with self.assertRaises(SSRFBlockedError):
                    self.public_validator.validate(bad_url)

    def test_blocks_localhost_private_and_metadata_ips(self) -> None:
        for bad_url in (
            "http://localhost:8000/admin",
            "http://127.0.0.1:6379/",
            "http://[::1]:8000/",
            "http://10.0.0.1/internal",
            "http://172.16.0.10/",
            "http://192.168.1.1/",
            "http://169.254.169.254/latest/meta-data/",
            "http://metadata.google.internal/",
            "http://postgres.internal:5432/",
            "http://rebind.test/",
            "http://meta.test/",
        ):
            with self.subTest(bad_url=bad_url):
                with self.assertRaises(SSRFBlockedError):
                    self.public_validator.validate(bad_url)


if __name__ == "__main__":
    unittest.main()
