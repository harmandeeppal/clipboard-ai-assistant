from __future__ import annotations

import pytest

from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.ui.web_assets import load_web_document, web_assets_dir


@pytest.mark.parametrize("name", ["command_bar.html", "settings.html", "hud.html"])
def test_loads_self_contained_html_with_csp_and_tokens(name: str) -> None:
    html = load_web_document(name)
    assert "Content-Security-Policy" in html
    assert "default-src 'none'" in html
    assert "--glass-shell:" in html
    assert "backdrop-filter:" in html
    assert "/*__INLINE_TOKENS_CSS__*/" not in html
    assert "innerHTML" not in html


@pytest.mark.parametrize("bad_name", ["../secret.html", "sub/file.html", "index.js", ""])
def test_rejects_invalid_or_traversal_asset_names(bad_name: str) -> None:
    with pytest.raises(ClipboardAIError):
        load_web_document(bad_name)


def test_web_assets_dir_uses_meipass_when_frozen(monkeypatch, tmp_path) -> None:
    fake_bundle = tmp_path / "clipboard_ai" / "ui" / "web"
    fake_bundle.mkdir(parents=True)
    monkeypatch.setattr("sys._MEIPASS", str(tmp_path), raising=False)
    assert web_assets_dir() == fake_bundle
