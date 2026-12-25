"""Outbound URL validation and bounded retry backoff helpers."""

from __future__ import annotations

import ipaddress
import random
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from clipboard_ai.domain.errors import UnsafeUrlError

if TYPE_CHECKING:
    from collections.abc import Callable

_LOOPBACK_HOSTNAMES = frozenset({"localhost"})


def _is_loopback_host(hostname: str) -> bool:
    normalized = hostname.lower().rstrip(".")
    if normalized in _LOOPBACK_HOSTNAMES:
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def require_safe_base_url(url: str) -> str:
    """Validate that an outbound base URL uses HTTPS or loopback HTTP.

    Args:
        url: Candidate base URL string.

    Returns:
        Normalized URL with trailing slash stripped.

    Raises:
        UnsafeUrlError: If the URL uses cleartext HTTP to a non-loopback host,
            contains embedded credentials, or has an unsupported scheme.
    """
    if not isinstance(url, str) or not url.strip():
        raise UnsafeUrlError("Base URL must be a non-empty string.")

    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)

    if parsed.username is not None or parsed.password is not None:
        raise UnsafeUrlError("Embedded credentials in base URL are forbidden.")
    if not parsed.hostname:
        raise UnsafeUrlError(f"Base URL is missing a valid hostname: '{cleaned}'.")

    scheme = parsed.scheme.lower()
    if scheme == "https":
        return cleaned
    if scheme == "http" and _is_loopback_host(parsed.hostname):
        return cleaned

    raise UnsafeUrlError(
        f"Unsafe outbound base URL '{cleaned}': only https:// or http:// to loopback hosts is permitted."
    )


def compute_backoff_delay_s(
    attempt: int,
    base_delay_s: float,
    *,
    jitter_ratio: float = 0.25,
    max_delay_s: float = 10.0,
    uniform_fn: Callable[[float, float], float] = random.uniform,
) -> float:
    """Compute bounded exponential backoff delay with symmetric jitter.

    Args:
        attempt: Zero-based retry attempt number.
        base_delay_s: Base delay in seconds (>= 0).
        jitter_ratio: Fraction of delay added/subtracted as jitter in [0, 1].
        max_delay_s: Maximum delay cap in seconds (> 0).
        uniform_fn: Random sampling callable injected for deterministic tests.

    Returns:
        Non-negative sleep duration in seconds.

    Raises:
        ValueError: If numeric arguments are out of range.
    """
    if attempt < 0:
        raise ValueError("attempt must be >= 0.")
    if base_delay_s < 0.0:
        raise ValueError("base_delay_s must be >= 0.")
    if not (0.0 <= jitter_ratio <= 1.0):
        raise ValueError("jitter_ratio must be between 0.0 and 1.0.")
    if max_delay_s <= 0.0:
        raise ValueError("max_delay_s must be > 0.")

    if base_delay_s == 0.0:
        return 0.0

    raw_delay = min(base_delay_s * (2**attempt), max_delay_s)
    jitter = raw_delay * jitter_ratio
    return max(0.0, uniform_fn(raw_delay - jitter, raw_delay + jitter))
