"""Validate URI syntax locally without fetching or resolving the destination."""
import ipaddress
import re
from urllib.parse import urlsplit
from rfc3986_validator import validate_rfc3986


def destination_url(value: str) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= 2048:
        raise ValueError("Invalid destination URL")
    if not value.isascii() or not validate_rfc3986(value, rule="URI"):
        raise ValueError("Use an encoded HTTP(S) URI")
    if re.search(r"%(?![0-9A-Fa-f]{2})", value):
        raise ValueError("Malformed percent escape")
    try:
        parts = urlsplit(value)
        if parts.scheme.lower() not in {"http", "https"} or not parts.netloc or not parts.hostname or "@" in parts.netloc:
            raise ValueError("Invalid URL authority")
        if parts.netloc.endswith(":") or (parts.port is not None and not 1 <= parts.port <= 65535):
            raise ValueError("Invalid URL port")
        host = parts.hostname
        if ":" in host:
            ipaddress.IPv6Address(host)
        elif re.fullmatch(r"[0-9.]+", host):
            ipaddress.IPv4Address(host)
        elif not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                     for label in (host[:-1] if host.endswith(".") else host).split(".")) or len(host) > 253:
            raise ValueError("Invalid hostname")
    except (ValueError, UnicodeError):
        raise ValueError("Invalid destination URL") from None
    # Normalize only scheme case, as specified; preserve authority/path/query/fragment bytes.
    return parts.scheme.lower() + value[value.index(":"):]
