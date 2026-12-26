"""Paths for installed resources and writable application data."""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSET_DIR = PROJECT_ROOT / "assets"
SHADER_DIR = Path(__file__).resolve().parent / "shaders"
FORMULA_SEED_DIR = ASSET_DIR / "formula-cache"
BUNDLED_TYPST = PROJECT_ROOT / "typst" / ("typst.exe" if sys.platform == "win32" else "typst")
IS_COMPILED = "__compiled__" in globals()


def _data_directory() -> Path:
    if override := os.environ.get("MATHCARDS_DATA_DIR"):
        return Path(override).expanduser().resolve()
    if not IS_COMPILED:
        return PROJECT_ROOT / "cache" / "rewrite"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Mathcards"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "Mathcards"
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "mathcards"


CACHE_DIR = _data_directory()
FONT_PATH = str(ASSET_DIR / "fonts" / "Libron-Regular.ttf")
ITALIC_FONT_PATH = str(ASSET_DIR / "fonts" / "Libron-Italic.ttf")
WINDOW_SIZE = (1920, 1080)
OPPONENT_PLAY_HOLD_SECONDS = 1.15
