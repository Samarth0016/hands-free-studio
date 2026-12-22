import json
import subprocess
from pathlib import Path
from typing import Any


class MediaError(RuntimeError):
    """Rendering failed in a way a retry may fix."""


def _call(args: list[str], timeout: float, cwd: Path | None) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            args, cwd=cwd, timeout=timeout, capture_output=True, stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired as error:
        raise MediaError(f"{args[0]} did not finish within {timeout:.0f} seconds") from error
    except FileNotFoundError as error:
        raise MediaError(f"{args[0]} is not installed") from error
    if result.returncode:
        raise MediaError(f"{args[0]} failed: {result.stderr.strip()[-1200:] or f'exit code {result.returncode}'}")
    return result


def run(args: list[str], timeout: float, cwd: Path | None = None, loglevel: str = "error") -> str:
    """Run ffmpeg and return its stderr, which is where filters print measurements."""
    return _call(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", loglevel, *args], timeout, cwd).stderr


def probe(path: Path, timeout: float) -> dict[str, Any]:
    args = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)]
    return json.loads(_call(args, timeout, None).stdout)


def stream(info: dict[str, Any], kind: str) -> dict[str, Any] | None:
    return next((s for s in info.get("streams", []) if s.get("codec_type") == kind), None)
