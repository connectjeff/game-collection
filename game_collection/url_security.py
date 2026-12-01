from __future__ import annotations

import http.client
import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class UrlSecurityError(ValueError):
    pass


class _RejectRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise UrlSecurityError("CSV URL redirects are not allowed.")


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, port: int | None, pinned_ip: str, timeout: float, context: ssl.SSLContext):
        super().__init__(pinned_ip, port, timeout=timeout, context=context)
        self._pinned_host = host
        self._tunnel_host = None

    def connect(self):
        sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self._pinned_host)


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, port: int | None, pinned_ip: str):
        super().__init__()
        self.port = port
        self.pinned_ip = pinned_ip

    def http_open(self, req):
        return self.do_open(
            lambda host, timeout, **kwargs: http.client.HTTPConnection(
                self.pinned_ip, self.port, timeout=timeout,
            ),
            req,
        )


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, hostname: str, port: int | None, pinned_ip: str):
        super().__init__()
        self.hostname = hostname
        self.port = port
        self.pinned_ip = pinned_ip

    def https_open(self, req):
        return self.do_open(
            lambda host, timeout, context=None, check_hostname=None, **kwargs: _PinnedHTTPSConnection(
                self.hostname,
                self.port,
                self.pinned_ip,
                timeout,
                context or ssl.create_default_context(),
            ),
            req,
            context=self._context,
        )


def _validate_public_http_url(url: str) -> tuple[urllib.parse.SplitResult, str]:
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError as exc:
        raise UrlSecurityError("CSV URL is invalid.") from exc
    if parsed.scheme.lower() not in {"http", "https"}:
        raise UrlSecurityError("CSV URL must use HTTP or HTTPS.")
    if not parsed.hostname or parsed.username or parsed.password:
        raise UrlSecurityError("CSV URL must contain a public hostname.")

    try:
        addresses = {address[4][0] for address in socket.getaddrinfo(parsed.hostname, parsed.port)}
    except (socket.gaierror, OSError) as exc:
        raise UrlSecurityError("CSV URL hostname could not be resolved.") from exc
    if not addresses:
        raise UrlSecurityError("CSV URL hostname could not be resolved.")
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise UrlSecurityError("CSV URL hostname resolved to an invalid address.") from exc
        if not ip.is_global:
            raise UrlSecurityError("CSV URL must not point to a non-public address.")
    return parsed, next(iter(addresses))


def read_public_csv(url: str, *, headers: dict[str, str], timeout: float) -> str:
    parsed, pinned_ip = _validate_public_http_url(url)
    request = urllib.request.Request(url, headers=headers)
    if parsed.scheme == "https":
        handler = _PinnedHTTPSHandler(parsed.hostname, parsed.port, pinned_ip)
    else:
        handler = _PinnedHTTPHandler(parsed.port, pinned_ip)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _RejectRedirectHandler(), handler)
    with opener.open(request, timeout=timeout) as response:
        return response.read().decode("utf-8-sig")


def validate_http_url(url: str, *, allowed_hosts: set[str] | None = None) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise UrlSecurityError(f"Unsupported URL scheme: {parsed.scheme or '<none>'}")
    if not parsed.hostname:
        raise UrlSecurityError("HTTP URL must include a hostname.")
    if parsed.username or parsed.password:
        raise UrlSecurityError("Credentials in URLs are not allowed.")
    if allowed_hosts and parsed.hostname.casefold() not in {host.casefold() for host in allowed_hosts}:
        raise UrlSecurityError(f"Unexpected URL host: {parsed.hostname}")
    return url


def http_request(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    method: str | None = None,
    data: bytes | str | None = None,
    timeout: float = 20,
    allowed_hosts: set[str] | None = None,
) -> bytes:
    safe_url = validate_http_url(url, allowed_hosts=allowed_hosts)
    encoded_data = data.encode("utf-8") if isinstance(data, str) else data
    request = urllib.request.Request(
        safe_url,
        data=encoded_data,
        headers=headers or {},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        final_url = response.geturl()
        if final_url:
            validate_http_url(final_url, allowed_hosts=allowed_hosts)
        return response.read()


def final_http_url(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    method: str | None = "HEAD",
    timeout: float = 20,
    allowed_hosts: set[str] | None = None,
) -> str:
    safe_url = validate_http_url(url, allowed_hosts=allowed_hosts)
    request = urllib.request.Request(safe_url, headers=headers or {}, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:  # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        final_url = response.geturl()
    return validate_http_url(final_url or safe_url, allowed_hosts=allowed_hosts)


def read_http_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    method: str | None = None,
    data: bytes | str | None = None,
    timeout: float = 20,
    allowed_hosts: set[str] | None = None,
) -> Any:
    return json.loads(
        http_request(
            url,
            headers=headers,
            method=method,
            data=data,
            timeout=timeout,
            allowed_hosts=allowed_hosts,
        ).decode("utf-8")
    )
