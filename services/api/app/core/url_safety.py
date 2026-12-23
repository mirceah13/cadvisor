"""
Guards for fetching user-supplied URLs (knowledge-base URL ingestion).

Without these a user could make the worker fetch internal services
(MinIO, the AI service, cloud metadata endpoints) and read the response
back through knowledge-base search (SSRF).
"""
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests

MAX_REDIRECTS = 5
MAX_RESPONSE_BYTES = 20 * 1024 * 1024  # 20 MB


class UnsafeURLError(ValueError):
    """The URL is not allowed to be fetched."""


def validate_public_url(url: str) -> str:
    """Return the URL if it is http(s) and resolves only to public addresses."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeURLError("Only http and https URLs are allowed")
    host = parsed.hostname
    if not host:
        raise UnsafeURLError("URL has no host")

    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, ValueError):
        raise UnsafeURLError("URL host could not be resolved")

    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise UnsafeURLError("URL points to a private or reserved address")
    return url


def fetch_public_url(url: str, timeout: int = 30) -> bytes:
    """
    GET a user-supplied URL, validating every redirect hop and capping the
    body size. Raises UnsafeURLError or requests.RequestException.
    """
    for _ in range(MAX_REDIRECTS + 1):
        validate_public_url(url)
        with requests.get(url, timeout=timeout, allow_redirects=False, stream=True) as response:
            if response.is_redirect or response.is_permanent_redirect:
                location = response.headers.get("Location")
                if not location:
                    raise UnsafeURLError("Redirect without a Location header")
                url = urljoin(url, location)
                continue

            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise UnsafeURLError("Response is larger than the allowed size")
            return bytes(body)

    raise UnsafeURLError("Too many redirects")
