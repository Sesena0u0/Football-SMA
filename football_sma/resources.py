"""Resource and user-data paths for source runs and one-file executables."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def bundle_root() -> Path:
    """Root of bundled resources (PyInstaller extracts to ``sys._MEIPASS``)."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root)
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    """Path to a read-only resource shipped with the game."""
    return bundle_root().joinpath(*parts)


def user_data_path(*parts: str) -> Path:
    """Writable per-user directory for settings and saves."""
    if os.name == "nt":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = root / "FootballSMA"
    path.mkdir(parents=True, exist_ok=True)
    return path.joinpath(*parts)


__all__ = ["bundle_root", "resource_path", "user_data_path"]
