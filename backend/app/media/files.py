"""Finished files are written whole and carry a key of their inputs, so a retry reuses only what still matches."""
import hashlib
import json
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


def key_of(*inputs: Any) -> str:
    return hashlib.sha256(json.dumps(inputs, default=str, ensure_ascii=False).encode()).hexdigest()[:24]


def _key_path(path: Path) -> Path:
    return path.with_name(path.name + ".key")


def stored_key(path: Path) -> str:
    key_path = _key_path(path)
    return key_path.read_text() if key_path.exists() else ""


def is_current(path: Path, key: str) -> bool:
    return path.exists() and path.stat().st_size > 0 and stored_key(path) == key


@contextmanager
def replacing(path: Path, key: str = "") -> Iterator[Path]:
    """Yield a temp path next to `path`; move it into place only if the block succeeds."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".tmp-{uuid.uuid4().hex[:8]}{path.suffix}")
    try:
        yield temp
        # Drop the old key first: a crash between the two steps must not leave a new file under an old key.
        _key_path(path).unlink(missing_ok=True)
        os.replace(temp, path)
        if key:
            _key_path(path).write_text(key)
    finally:
        temp.unlink(missing_ok=True)
