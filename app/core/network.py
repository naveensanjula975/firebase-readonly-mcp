"""Shared validation for configured URLs, request authorities and trusted proxies."""

from __future__ import annotations

import re
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit

from app.core.exceptions import Forbidden, ServiceError

LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def hostname(value: str) -> bool:
    return 0 < len(value) <= 253 and all(LABEL.fullmatch(part) for part in value.split("."))


def _authority(value: str) -> bool:
    host, separator, port = value.partition(":")
    return hostname(host.lower()) and (
        not separator
        or (bool(re.fullmatch(r"[0-9]{1,5}", port)) and 0 < int(port) <= 65535)
    )


def web_url(value: str, *, origin: bool = False, https_only: bool = True) -> bool:
    if not value.isascii() or not value.isprintable() or any(c in value for c in " \\?#"):
        return False
    try:
        url = urlsplit(value)
    except ValueError:
        return False
    return (
        (url.scheme == "https" or (not https_only and url.scheme == "http"))
        and _authority(url.netloc)
        and (not origin or value == f"{url.scheme}://{url.netloc}")
    )


def validate_proxies(value: str) -> None:
    """Only accept explicit IP addresses or restricted networks for proxy headers."""
    if not value:
        return
    for peer in value.split(","):
        if "/" in peer:
            if ip_network(peer).prefixlen == 0:
                raise ValueError("Do not trust forwarded headers from every network")
        else:
            ip_address(peer)


def check_authority(
    host: str, origin: str | None, allowed_hosts: list[str], allowed_origins: list[str]
) -> None:
    if not _authority(host) or host.partition(":")[0].lower() not in allowed_hosts:
        raise ServiceError(400, "invalid_host")
    if origin is not None and origin not in allowed_origins:
        raise Forbidden()
