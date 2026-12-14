"""Project-relative resource paths shared by the app and graphical checks."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSET_DIR = PROJECT_ROOT / "assets"
CACHE_DIR = PROJECT_ROOT / "cache" / "rewrite"
FONT_PATH = str(ASSET_DIR / "fonts" / "Libron-Regular.ttf")
WINDOW_SIZE = (1920, 1080)
