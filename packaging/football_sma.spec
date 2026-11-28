# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-file build for Football SMA."""

from __future__ import annotations

import os
import platform
import sys
from pathlib import Path

SPEC_DIR = Path(SPECPATH).resolve()
ROOT = SPEC_DIR.parent if SPEC_DIR.name == "packaging" else SPEC_DIR


def build_platform() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def build_arch() -> str:
    requested = os.environ.get("BUILD_ARCH", "").strip().lower()
    if requested:
        return requested
    machine = platform.machine().lower()
    return "arm64" if machine in ("arm64", "aarch64") else "x64"


PLATFORM = build_platform()
ARCH = build_arch()
NAME = f"FootballSMA-{PLATFORM}-{ARCH}"
CONSOLE = sys.platform.startswith("linux") or os.environ.get("BUILD_CONSOLE", "").strip() == "1"

if sys.platform.startswith("win"):
    ICON = str(ROOT / "assets" / "icon.ico")
elif sys.platform == "darwin":
    ICON = str(ROOT / "assets" / "icon.icns")
else:
    ICON = None

datas = [
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "teams"), "teams"),
    (str(ROOT / "config"), "config"),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "README.md"), "."),
]

hiddenimports = [
    "mesa",
    "mesa.agent",
    "mesa.space",
    "mesa.datacollection",
    "pygame",
    "numpy",
    "scipy",
    "scipy.spatial",
    "pandas",
]

excludes = [
    "pytest",
    "IPython",
    "jupyter",
    "notebook",
    "matplotlib",
    "solara",
    "reacton",
    "altair",
    "networkx",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=CONSOLE,
    icon=ICON,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
