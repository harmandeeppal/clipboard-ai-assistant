"""Exception hierarchy for Clipboard AI Assistant."""

from __future__ import annotations


class ClipboardAIError(Exception):
    """Base exception for all expected application errors."""


class ConfigError(ClipboardAIError):
    """Raised when configuration loading or validation fails."""


class UnsafeUrlError(ConfigError):
    """Raised when an outbound URL fails the HTTPS/loopback safety policy."""


class ProviderError(ClipboardAIError):
    """Raised when an external AI or speech provider call fails."""


class ProviderTimeoutError(ProviderError):
    """Raised when an external provider call exceeds its timeout."""


class ProviderRateLimitError(ProviderError):
    """Raised when an external provider rejects a request with HTTP 429."""


class RecordingError(ClipboardAIError):
    """Raised when microphone audio capture fails."""


class ClipboardError(ClipboardAIError):
    """Raised when clipboard capture or replacement fails validation or OS access."""
