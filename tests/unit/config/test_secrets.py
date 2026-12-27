import pytest

from clipboard_ai.config.secrets import ChainedSecretStore, EnvSecretStore, InMemorySecretStore


def test_in_memory_and_chained_secret_store():
    primary = EnvSecretStore({"GEMINI_API_KEY": "env-key"})
    secondary = InMemorySecretStore({"GEMINI_API_KEY": "ring-key", "OTHER_KEY": "other"})
    chained = ChainedSecretStore(primary, secondary)

    # Env takes precedence over keyring.
    assert chained.get_secret("GEMINI_API_KEY") == "env-key"
    assert chained.get_secret("OTHER_KEY") == "other"
    assert chained.get_secret("MISSING") is None

    # Writes and deletes target writable secondary store.
    chained.set_secret("NEW_KEY", "  stored-val  ")
    assert secondary.get_secret("NEW_KEY") == "stored-val"
    chained.delete_secret("NEW_KEY")
    assert secondary.get_secret("NEW_KEY") is None


def test_rejects_blank_secret_and_readonly_env_write():
    store = InMemorySecretStore()
    with pytest.raises(ValueError, match="non-empty"):
        store.set_secret("K", "   ")

    env = EnvSecretStore({})
    with pytest.raises(NotImplementedError):
        env.set_secret("K", "v")
    with pytest.raises(NotImplementedError):
        env.delete_secret("K")
