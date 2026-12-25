import pytest

from clipboard_ai.domain.errors import UnsafeUrlError
from clipboard_ai.providers.http_safety import compute_backoff_delay_s, require_safe_base_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://generativelanguage.googleapis.com/", "https://generativelanguage.googleapis.com"),
        ("http://localhost:8080/", "http://localhost:8080"),
        ("http://127.0.0.1:11434", "http://127.0.0.1:11434"),
        ("http://[::1]:8000/", "http://[::1]:8000"),
    ],
)
def test_require_safe_base_url_allows_https_and_loopback(raw: str, expected: str):
    assert require_safe_base_url(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "http://api.example.com",
        "ftp://localhost:21",
        "https://user:pass@example.com",
        "https://",
    ],
)
def test_require_safe_base_url_rejects_unsafe_urls(raw: str):
    with pytest.raises(UnsafeUrlError):
        require_safe_base_url(raw)


def test_compute_backoff_delay_monotonic_and_capped():
    midpoint = lambda low, high: (low + high) / 2.0  # noqa: E731
    assert compute_backoff_delay_s(0, 0.5, uniform_fn=midpoint) == pytest.approx(0.5)
    assert compute_backoff_delay_s(1, 0.5, uniform_fn=midpoint) == pytest.approx(1.0)
    assert compute_backoff_delay_s(10, 0.5, max_delay_s=4.0, uniform_fn=midpoint) == pytest.approx(4.0)
    assert compute_backoff_delay_s(0, 0.0, uniform_fn=midpoint) == 0.0


def test_compute_backoff_rejects_invalid_inputs():
    with pytest.raises(ValueError, match="attempt"):
        compute_backoff_delay_s(-1, 0.5)
    with pytest.raises(ValueError, match="base_delay_s"):
        compute_backoff_delay_s(0, -0.1)
