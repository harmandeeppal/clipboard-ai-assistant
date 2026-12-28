# PyInstaller spec for Clipboard AI Assistant (Windows x64)
# Built on GitHub Actions windows-latest via .github/workflows/release-windows.yml

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

repo_root = Path(SPECPATH).resolve().parents[1]
datas = [
    (str(repo_root / "config" / "default_config.json"), "config"),
    (str(repo_root / "src" / "clipboard_ai" / "ui" / "web"), "clipboard_ai/ui/web"),
    *collect_data_files("customtkinter"),
    *collect_data_files("webview"),
]
hiddenimports = [
    "pystray._win32",
    "keyring.backends.Windows",
    "PIL._tkinter_finder",
    "webview",
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "clr_loader",
    "pythonnet",
    *collect_submodules("customtkinter"),
]

a = Analysis(
    [str(repo_root / "launch.py")],
    pathex=[str(repo_root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["faster_whisper", "torch", "ctranslate2", "pytest", "mypy", "ruff"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ClipboardAIAssistant",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(repo_root / "src" / "clipboard_ai" / "ui" / "web" / "app_icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ClipboardAIAssistant",
)
