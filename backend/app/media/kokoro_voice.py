"""Built-in Hindi voices: Kokoro-82M on the CPU, offline after the first download, Apache 2.0 licence."""
import json
import threading
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from ..config import Settings
from .ffmpeg import MediaError
from .files import replacing

REVISION = "1939ad2a8e416c0acfeecc08a694d14ef25f2231"
BASE_URL = f"https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/{REVISION}"
SPEAKERS = ("hm_psi", "hm_omega", "hf_alpha", "hf_beta", "bm_george", "am_onyx", "am_michael", "af_nicole")
FILES = {"tokenizer.json": "tokenizer.json", "model.onnx": "onnx/model.onnx", **{f"{s}.bin": f"voices/{s}.bin" for s in SPEAKERS}}
RATE = 24_000
MAX_TOKENS = 500
_lock = threading.Lock()


def _folder(settings: Settings) -> Path:
    return settings.voices_dir / "kokoro"


def ready(settings: Settings) -> bool:
    return all((_folder(settings) / name).exists() for name in FILES)


def ensure(settings: Settings, client: httpx.Client | None = None) -> None:
    """Download any missing file. Safe to call at startup and before every render."""
    with _lock:
        if ready(settings):
            return
        with client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60, connect=20)) as http:
            for name, source in FILES.items():
                if not (_folder(settings) / name).exists():
                    _download(http, f"{BASE_URL}/{source}", _folder(settings) / name)


def _download(client: httpx.Client, url: str, target: Path) -> None:
    try:
        with replacing(target) as temp:
            with client.stream("GET", url) as response, temp.open("wb") as out:
                response.raise_for_status()
                for chunk in response.iter_bytes(1 << 20):
                    out.write(chunk)
            expected = response.headers.get("content-length")
            if expected and not response.headers.get("content-encoding") and temp.stat().st_size != int(expected):
                raise MediaError(f"Voice file {target.name} arrived incomplete")
    except httpx.HTTPError as error:
        raise MediaError(f"Could not download voice file {target.name}: {error}") from error


@lru_cache(maxsize=1)
def _model(folder: Path) -> tuple[Any, dict[str, int], Any]:
    import onnxruntime
    from piper_tts.phonemize_espeak import EspeakPhonemizer

    vocabulary = json.loads((folder / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
    return onnxruntime.InferenceSession(str(folder / "model.onnx"), providers=["CPUExecutionProvider"]), vocabulary, EspeakPhonemizer()


def speak(text: str, blend: dict[str, float], speed: float, target: Path, settings: Settings) -> None:
    from piper_tts.phonemize_espeak import ESPEAK_LOCK

    folder = _folder(settings)
    with _lock:
        session, vocabulary, phonemizer = _model(folder)
    with ESPEAK_LOCK:
        phonemes = " ".join("".join(sentence) for sentence in phonemizer.phonemize("hi", text))
    tokens = [vocabulary[p] for p in phonemes if p in vocabulary]
    if not 0 < len(tokens) <= MAX_TOKENS:
        raise MediaError(f"The voice can't say this line, it has {len(tokens)} sounds: {text[:60]}")
    # Each speaker file holds one style for every possible length of a line.
    style = sum(share * np.fromfile(folder / f"{name}.bin", np.float32).reshape(-1, 1, 256)[len(tokens)] for name, share in blend.items())
    samples = session.run(None, {
        "input_ids": np.array([[0, *tokens, 0]], np.int64), "style": style.astype(np.float32), "speed": np.array([speed], np.float32),
    })[0].squeeze()
    peak = float(np.abs(samples).max())
    if not np.isfinite(peak) or peak == 0:
        raise MediaError(f"The voice came out silent for: {text[:60]}")
    with wave.open(str(target), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((samples * min(1.0, 0.95 / peak) * 32767).astype(np.int16).tobytes())
