import socket

import pytest

from app.core.errors import UnsafeUrlError
from app.core.url_guard import validate_public_url


def test_accepts_public_https_url():
    validated = validate_public_url("https://github.com/acme/demo", resolve_dns=False)
    assert validated.hostname == "github.com"
    assert validated.scheme == "https"


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/acme/demo",
        "ftp://github.com/acme/demo",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:pass@github.com/acme/demo",
        "https://localhost/acme",
        "https://127.0.0.1/acme",
        "https://10.0.0.5/acme",
        "https://192.168.1.10/acme",
        "https://172.16.0.1/acme",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/acme",
        "https://[::ffff:127.0.0.1]/acme",
        "https://metadata.google.internal/computeMetadata",
        "https://service.internal/acme",
        "https://printer.local/acme",
        "https://0.0.0.0/acme",
        "https://8.8.8.8/acme",  # public IP but not allowed host when host list given
        "not-a-url",
        "",
        "https://" + "a" * 3000 + ".com",
    ],
)
def test_rejects_unsafe_urls(url):
    with pytest.raises(UnsafeUrlError):
        validate_public_url(url, allowed_hosts={"github.com"}, resolve_dns=False)


def test_http_allowed_only_when_explicitly_enabled():
    validated = validate_public_url("http://github.com/acme/demo", resolve_dns=False, allow_http=True)
    assert validated.scheme == "http"


def test_rejects_host_that_resolves_to_private_ip(monkeypatch):
    def fake_getaddrinfo(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://evil.example.com/repo", resolve_dns=True)


def test_accepts_host_that_resolves_to_public_ip(monkeypatch):
    def fake_getaddrinfo(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("140.82.112.3", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    validated = validate_public_url("https://github.com/acme/demo", allowed_hosts={"github.com"})
    assert validated.hostname == "github.com"


def test_unresolvable_host_is_rejected(monkeypatch):
    def fake_getaddrinfo(host, port, type=0):
        raise socket.gaierror("no such host")

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://does-not-exist.example.com/x")
