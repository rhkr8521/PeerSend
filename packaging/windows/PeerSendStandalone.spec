# -*- mode: python ; coding: utf-8 -*-
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)


PROJECT_ROOT = Path.cwd()
ENTRY_SCRIPT = PROJECT_ROOT / "peersend.py"
WEB_DIST_DIR = PROJECT_ROOT / "web" / "dist"
ICON_PATH = PROJECT_ROOT / "icon.png"
VERSION = re.search(r'ENGINE_VERSION = "([\d.]+)"', (PROJECT_ROOT / "engine" / "version.py").read_text(encoding="utf-8")).group(1)
NUMBERS = tuple(map(int, (VERSION + ".0").split(".")))
TEXTS = {"CompanyName": "rhkr8521", "FileDescription": "PeerSend", "FileVersion": VERSION, "ProductName": "PeerSend", "ProductVersion": VERSION}
VERSION_INFO = VSVersionInfo(ffi=FixedFileInfo(filevers=NUMBERS, prodvers=NUMBERS), kids=[
    StringFileInfo([StringTable("040904B0", [StringStruct(k, v) for k, v in TEXTS.items()])]), VarFileInfo([VarStruct("Translation", [1033, 1200])])])
datas = [
    (str(WEB_DIST_DIR), "web/dist"),
    (str(PROJECT_ROOT / "dist" / "window"), "window"),  # build_window.ps1이 만든다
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
    *collect_submodules("keyring"),
    *collect_submodules("engine"),
    *collect_submodules("zeroconf"),
    "tkinter",
    "tkinter.ttk",
    "tkinter.filedialog",
    "tkinter.messagebox",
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
    excludes=[],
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
    icon=str(PROJECT_ROOT / "packaging" / "windows" / "PeerSend.ico"),
    version=VERSION_INFO,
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
