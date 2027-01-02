# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata


PROJECT_ROOT = Path.cwd()
ENTRY_SCRIPT = PROJECT_ROOT / "peersend.py"
WEB_DIST_DIR = PROJECT_ROOT / "web" / "dist"
ICON_PATH = PROJECT_ROOT / "icon.png"


datas = [
    (str(WEB_DIST_DIR), "web/dist"),
    (str(PROJECT_ROOT / "desktop" / "window_gtk.py"), "desktop"),
]

if ICON_PATH.exists():
    datas.append((str(ICON_PATH), "."))

metadata = []
for package in ("fastapi", "uvicorn", "aiohttp", "websockets", "psutil", "certifi", "pydantic", "pydantic_core", "keyring"):
    metadata += copy_metadata(package)

hiddenimports = [
    *collect_submodules("fastapi"),
    *collect_submodules("pydantic"),
    *collect_submodules("pydantic_core"),
    *collect_submodules("uvicorn"),
    *collect_submodules("aiohttp"),
    *collect_submodules("websockets"),
    *collect_submodules("engine"),
    "desktop.autostart",
    *collect_submodules("zeroconf"),
    *collect_submodules("keyring"),
]

a = Analysis(
    [str(ENTRY_SCRIPT)],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=datas + metadata,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "gi"],  # 파일은 zenity나 kdialog로 고르고, 창은 시스템의 Python이 연다
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PeerSend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PeerSend",
)
