"""Secret storage protocol and OS keyring / environment adapters."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping

logger = logging.getLogger(__name__)

DEFAULT_KEYRING_SERVICE = "clipboard-ai-assistant"


class SecretStore(Protocol):
    """Minimal key-value interface for storing sensitive API credentials."""

    def get_secret(self, key: str) -> str | None:
        """Return stored secret value for ``key``, or ``None`` if absent."""

    def set_secret(self, key: str, value: str) -> None:
        """Persist ``value`` securely under ``key``."""

    def delete_secret(self, key: str) -> None:
        """Remove ``key`` if present."""


class InMemorySecretStore:
    """In-memory ``SecretStore`` for deterministic offline tests."""

    def __init__(self, initial: Mapping[str, str] | None = None) -> None:
        self._data: dict[str, str] = dict(initial) if initial is not None else {}

    def get_secret(self, key: str) -> str | None:
        """Return stored value or ``None``."""
        value = self._data.get(key)
        return value if value else None

    def set_secret(self, key: str, value: str) -> None:
        """Store non-empty ``value`` under ``key``."""
        if not value.strip():
            raise ValueError("Secret value must be non-empty.")
        self._data[key] = value.strip()

    def delete_secret(self, key: str) -> None:
        """Delete ``key`` if present."""
        self._data.pop(key, None)


class EnvSecretStore:
    """Read-only ``SecretStore`` backed by a mapping such as ``os.environ``."""

    def __init__(self, environ: Mapping[str, str]) -> None:
        self._environ = environ

    def get_secret(self, key: str) -> str | None:
        """Return stripped environment variable value, or ``None``."""
        raw = self._environ.get(key)
        return raw.strip() if raw and raw.strip() else None

    def set_secret(self, key: str, value: str) -> None:
        """Unsupported for read-only environment stores."""
        _ = (key, value)
        raise NotImplementedError("Environment secret store is read-only.")

    def delete_secret(self, key: str) -> None:
        """Unsupported for read-only environment stores."""
        _ = key
        raise NotImplementedError("Environment secret store is read-only.")


class KeyringSecretStore:
    """OS credential store adapter wrapping ``keyring`` lazily.

    Stores secrets in Windows Credential Manager, macOS Keychain, or Linux
    Secret Service without writing plaintext keys to JSON files.
    """

    def __init__(self, *, service_name: str = DEFAULT_KEYRING_SERVICE) -> None:
        self._service_name = service_name

    def get_secret(self, key: str) -> str | None:
        """Read ``key`` from the OS keyring, returning ``None`` if unavailable."""
        try:
            import keyring

            value = keyring.get_password(self._service_name, key)
            return value.strip() if isinstance(value, str) and value.strip() else None
        except Exception:
            logger.debug("OS keyring read unavailable for '%s'.", key, exc_info=True)
            return None

    def set_secret(self, key: str, value: str) -> None:
        """Store ``value`` in the OS keyring."""
        if not value.strip():
            raise ValueError("Secret value must be non-empty.")
        import keyring

        keyring.set_password(self._service_name, key, value.strip())

    def delete_secret(self, key: str) -> None:
        """Delete ``key`` from the OS keyring if present."""
        import keyring
        from keyring.errors import PasswordDeleteError

        try:
            keyring.delete_password(self._service_name, key)
        except PasswordDeleteError:
            return


class ChainedSecretStore:
    """Read from ``primary`` first, falling back to ``secondary``; write to ``secondary``."""

    def __init__(self, primary: SecretStore, secondary: SecretStore) -> None:
        self._primary = primary
        self._secondary = secondary

    def get_secret(self, key: str) -> str | None:
        """Return first non-empty secret found across stores."""
        return self._primary.get_secret(key) or self._secondary.get_secret(key)

    def set_secret(self, key: str, value: str) -> None:
        """Persist secret in the writable ``secondary`` store."""
        self._secondary.set_secret(key, value)

    def delete_secret(self, key: str) -> None:
        """Remove secret from the writable ``secondary`` store."""
        self._secondary.delete_secret(key)
