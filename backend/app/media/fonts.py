"""Real glyph widths of the caption font, so line breaks and nameplates are measured, not guessed."""
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

FAMILY = "Noto Sans"
_KNOWN = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSans-Bold.ttf",
)


@lru_cache
def _bold_path() -> str:
    for path in _KNOWN:
        if Path(path).exists():
            return path
    if shutil.which("fc-match"):
        found = subprocess.run(["fc-match", "-f", "%{file}", f"{FAMILY}:bold"], capture_output=True, text=True, timeout=20)
        if found.stdout and Path(found.stdout).exists():
            return found.stdout
    return ""


@lru_cache
def bold(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(_bold_path(), size) if _bold_path() else ImageFont.load_default(size)


def width(text: str, size: int) -> float:
    return bold(size).getlength(text)


def ass_size(size: int) -> int:
    """libass sizes a font by ascent + descent, Pillow by the em square."""
    return round(size * sum(bold(1000).getmetrics()) / 1000)
