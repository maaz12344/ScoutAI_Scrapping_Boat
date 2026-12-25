"""SSRF-safe URL validation with DNS resolution and IP range enforcement."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlparse

_ALLOWED_SCHEMES = {"http", "https"}
_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
}


class SSRFBlockedError(ValueError):
    """Raised when a URL fails SSRF or scheme security checks."""


ResolverFn = Callable[[str, int], list[str]]


def _default_dns_resolver(hostname: str, port: int) -> list[str]:
    """Resolve hostname to unique IPv4/IPv6 strings."""
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr and isinstance(sockaddr[0], str):
            ip_str = sockaddr[0].split("%")[0]
            if ip_str not in ips:
                ips.append(ip_str)
    return ips


def _is_unsafe_ip(ip_str: str) -> bool:
    """Return True if IP address belongs to loopback, private, metadata, or non-global range."""
    ip_obj = ipaddress.ip_address(ip_str)
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


class URLSecurityValidator:
    """Validates outbound URLs against SSRF, unsafe schemes, credentials, and private networks."""

    def __init__(self, dns_resolver: ResolverFn | None = None) -> None:
        self._resolver = dns_resolver or _default_dns_resolver

    def validate(self, raw_url: str) -> str:
        """Validate raw_url and return normalized URL string, or raise SSRFBlockedError."""
        candidate = raw_url.strip()
        if not candidate:
            raise SSRFBlockedError("URL cannot be empty.")

        parsed = urlparse(candidate)
        scheme = parsed.scheme.lower()
        if scheme not in _ALLOWED_SCHEMES:
            raise SSRFBlockedError(f"Unsupported URL scheme '{scheme or 'none'}'. Only http/https allowed.")

        if parsed.username or parsed.password:
            raise SSRFBlockedError("Embedded URL credentials are not permitted.")

        hostname = (parsed.hostname or "").strip().lower().rstrip(".")
        if not hostname:
            raise SSRFBlockedError("URL must include a valid hostname.")

        if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
            raise SSRFBlockedError(f"Access to internal hostname '{hostname}' is blocked.")

        port = parsed.port or (443 if scheme == "https" else 80)

        # Direct IP literal check before DNS lookup
        try:
            literal_ip = ipaddress.ip_address(hostname)
        except ValueError:
            literal_ip = None

        if literal_ip is not None:
            if _is_unsafe_ip(str(literal_ip)):
                raise SSRFBlockedError(f"Access to non-public IP '{hostname}' is blocked.")
            return candidate

        try:
            resolved_ips = self._resolver(hostname, port)
        except OSError as exc:
            raise SSRFBlockedError(f"Unable to resolve hostname '{hostname}': {exc}") from exc

        if not resolved_ips:
            raise SSRFBlockedError(f"Hostname '{hostname}' resolved to no addresses.")

        for ip_str in resolved_ips:
            try:
                if _is_unsafe_ip(ip_str):
                    raise SSRFBlockedError(
                        f"Hostname '{hostname}' resolved to restricted IP '{ip_str}'."
                    )
            except ValueError as exc:
                raise SSRFBlockedError(f"Invalid resolved IP '{ip_str}'.") from exc

        return candidate
