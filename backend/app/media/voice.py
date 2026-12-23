"""The narrator. Gemini reads the whole script in one go, because one breath through the text sounds alive. Piper on the CPU takes over
when Gemini can't. Either way the reading is checked against the script, and every word gets its time."""
import base64
import io
import json
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
import numpy as np

from ..config import Settings
from . import align, files, piper_voice
from .ffmpeg import MediaError

Emit = Callable[[str, str, str], None]
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
WAITS = (10, 30)  # seconds, when Gemini is overloaded
START, TAIL = 0.12, 0.7  # seconds of quiet before the first word and after the last
FAR = 3.9  # a line further than this from its words says something else
PACES = (0.6, 1.7)  # against the other lines. Outside this a line was cut short, or read twice


class Unusable(Exception):
    """Why this voice can't be used, in words for the page."""


@dataclass(frozen=True)
class Narration:
    path: Path
    duration: float
    words: list[list[tuple[float, float]]]  # for each line, when each word starts and ends
    speaker: str


def narrate(lines: list[str], folder: Path, settings: Settings, emit: Emit, client: httpx.Client | None = None,
            sleep: Callable[[float], None] = time.sleep) -> Narration:
    path, times = folder / "voice.wav", folder / "voice.json"
    key = files.key_of(lines, settings.gemini_voice_models, settings.gemini_voice, settings.gemini_voice_style, bool(settings.gemini_api_key))
    if files.is_current(path, key) and times.exists():
        return Narration(path, **json.loads(times.read_text()))
    piper_voice.ensure(settings)
    if settings.gemini_api_key:
        with client or httpx.Client(timeout=httpx.Timeout(240, connect=20)) as http:
            for model in filter(None, map(str.strip, settings.gemini_voice_models.split(","))):
                try:
                    samples, rate = _ask_gemini(http, model, "\n".join(lines), settings, sleep)
                    found = align.align(samples, rate, lines, settings)
                    if wrong := _wrong_line(found):
                        raise Unusable(f"it left the script in line {wrong}")
                    return _keep(samples, rate, found, f"{settings.gemini_voice}, {model}", path, times, key)
                except (Unusable, httpx.HTTPError, MediaError) as error:
                    emit("voice", "warn", f"{model} could not read the script: {error}")
    emit("voice", "working", "Reading the script with Piper")
    samples, rate = _piper(lines, folder, settings)
    return _keep(samples, rate, align.align(samples, rate, lines, settings), "Piper", path, times, key)


def _wrong_line(found: align.Alignment) -> int:
    """The number of the first line that doesn't say what it should, or 0."""
    usual = float(np.median(found.pace))
    for number, (distance, pace) in enumerate(zip(found.distance, found.pace, strict=True), 1):
        if distance > FAR or not PACES[0] < pace / usual < PACES[1]:
            return number
    return 0


def _ask_gemini(http: httpx.Client, model: str, text: str, settings: Settings, sleep: Callable[[float], None]) -> tuple[np.ndarray, int]:
    said = {"type": "text", "text": text, "annotations": [{"type": "speech_metadata", "style": settings.gemini_voice_style}]}
    body = {
        "model": model, "input": [{"type": "user_input", "content": [said]}], "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": settings.gemini_voice}]},
    }
    for wait in (*WAITS, 0):
        answer = http.post(URL, json=body, headers={"x-goog-api-key": settings.gemini_api_key})
        if answer.status_code < 400:
            return _sound_in(answer.json())
        if (answer.status_code < 500 and answer.status_code != 429) or "PerDay" in answer.text or not wait:
            break
        sleep(wait)
    if answer.status_code == 429:
        raise Unusable("the free readings are used up for now")
    raise Unusable(f"Google answered with error {answer.status_code}")


def _sound_in(answer: object) -> tuple[np.ndarray, int]:
    """The answer holds one WAV file as text, somewhere inside."""
    found = [answer]
    while found:
        item = found.pop()
        if isinstance(item, dict):
            data = item.get("data")
            if isinstance(data, str) and data.startswith("UklG"):  # "RIFF"
                with wave.open(io.BytesIO(base64.b64decode(data))) as sound:
                    samples = np.frombuffer(sound.readframes(sound.getnframes()), np.int16).reshape(-1, sound.getnchannels())
                    if len(samples) < sound.getframerate():
                        break
                    return samples.mean(1) / 32768, sound.getframerate()
            found += item.values()
        elif isinstance(item, list):
            found += item
    raise Unusable("the answer had no sound in it")


def _piper(lines: list[str], folder: Path, settings: Settings) -> tuple[np.ndarray, int]:
    """Line by line, with a feeling that fits how the line ends."""
    pieces, temp = [], folder / "line.wav"
    folder.mkdir(parents=True, exist_ok=True)
    for line in lines:
        feeling = {"?": "mystery", "!": "excited"}.get(line.strip()[-1], "hopeful")
        piper_voice.speak(line, piper_voice.Speaker(piper_voice.SPEAKERS[0]), piper_voice.FEELINGS[feeling], temp, settings)
        with wave.open(str(temp)) as sound:
            pieces += [np.frombuffer(sound.readframes(sound.getnframes()), np.int16) / 32768, np.zeros(int(0.22 * piper_voice.RATE))]
    temp.unlink(missing_ok=True)
    return np.concatenate(pieces), piper_voice.RATE


def _keep(samples: np.ndarray, rate: int, found: align.Alignment, speaker: str, path: Path, times: Path, key: str) -> Narration:
    """Trim the silence around the reading and store it with its times."""
    first, last = found.words[0][0][0], found.words[-1][-1][1]
    begin = max(0, int((first - START) * rate))
    shift = begin / rate
    samples = samples[begin:int((last + TAIL) * rate)]
    samples = np.pad(samples, (0, max(0, int((last + TAIL) * rate) - begin - len(samples))))
    data = {"duration": round(len(samples) / rate, 3), "speaker": speaker,
            "words": [[(round(a - shift, 3), round(b - shift, 3)) for a, b in line] for line in found.words]}
    with files.replacing(times) as temp:
        temp.write_text(json.dumps(data))
    with files.replacing(path, key) as temp, wave.open(str(temp), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((samples * 0.95 / max(float(np.abs(samples).max()), 1e-6) * 32767).astype(np.int16).tobytes())
    return Narration(path, **data)
