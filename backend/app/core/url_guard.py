"""External URL validation (SSRF protection)."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.core.errors import UnsafeUrlError

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata",
}
BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")
ALLOWED_SCHEMES = {"https", "http"}


@dataclass(frozen=True)
class ValidatedUrl:
    url: str
    scheme: str
    hostname: str
    port: int | None
    path: str


def _is_blocked_ip(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _resolve_host(hostname: str, port: int | None) -> list[str]:
    try:
        infos = socket.getaddrinfo(hostname, port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeUrlError("The URL host name could not be resolved.") from exc
    return [info[4][0] for info in infos]


def validate_public_url(
    url: str,
    *,
    allowed_hosts: Iterable[str] | None = None,
    resolve_dns: bool = True,
    allow_http: bool = False,
) -> ValidatedUrl:
    """Validate that a URL points to a public host over http(s).

    Raises UnsafeUrlError for credentials in URL, non-http schemes, local or
    private hosts, private IP literals and (when resolve_dns is True) hosts
    that resolve to private addresses.
    """
    if not isinstance(url, str) or not url.strip() or len(url) > 2048:
        raise UnsafeUrlError("The URL is missing or too long.")
    raw = url.strip()
    try:
        parts = urlsplit(raw)
    except ValueError as exc:
        raise UnsafeUrlError("The URL cannot be parsed.") from exc

    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise UnsafeUrlError("Only http and https URLs are supported.")
    if scheme == "http" and not allow_http:
        raise UnsafeUrlError("Only https URLs are accepted.")
    if parts.username or parts.password:
        raise UnsafeUrlError("URLs must not contain credentials.")
    hostname = (parts.hostname or "").lower().rstrip(".")
    if not hostname:
        raise UnsafeUrlError("The URL has no host name.")
    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(BLOCKED_SUFFIXES):
        raise UnsafeUrlError("Local and internal hosts are not allowed.")
    try:
        port = parts.port
    except ValueError as exc:
        raise UnsafeUrlError("The URL port is not valid.") from exc

    if allowed_hosts is not None:
        allowed = {host.lower().rstrip(".") for host in allowed_hosts}
        if hostname not in allowed:
            raise UnsafeUrlError("This URL host is not supported for this source type.")

    try:
        ipaddress.ip_address(hostname)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False

    if is_ip_literal and _is_blocked_ip(hostname):
        raise UnsafeUrlError("Private and reserved IP addresses are not allowed.")

    if resolve_dns and not is_ip_literal:
        for address in _resolve_host(hostname, port):
            if _is_blocked_ip(address):
                raise UnsafeUrlError("The host resolves to a private or reserved address.")

    return ValidatedUrl(raw, scheme, hostname, port, parts.path or "/")
