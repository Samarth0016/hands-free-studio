"""Voice worker: spoken lines, synthesised ambience and the mastered audio track."""
import json
import re
import threading
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from ..config import Settings
from ..schemas import Line, PartSpec
from . import demo, ffmpeg, files

Emit = Callable[[str, str, str], None]

RATE = 48_000
LEAD_IN = 0.15
CARD_SECONDS = 2.6
CARD_DELAY = 0.3
VOICE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/{name}/medium/{file}"
SHOCK_EMOTIONS = {"shocked", "twist"}
HOPEFUL_EMOTIONS = {"hopeful", "realization", "resolved", "calm", "emotional"}


@dataclass(frozen=True)
class RoleVoice:
    name: str
    semitones: float = 0.0
    pace: float = 1.0
    echo: str = ""


ROLES: dict[str, RoleVoice] = {
    "narrator": RoleVoice("pratham"),
    "elder": RoleVoice("pratham", -1.6, 1.12),
    "villain": RoleVoice("pratham", -2.8, 1.05),
    "spirit": RoleVoice("pratham", -1.2, 1.08, "0.8:0.7:70|140:0.28|0.16"),
    "male": RoleVoice("rohan"),
    "hero": RoleVoice("rohan", -0.5, 0.98),
    "female": RoleVoice("priyamvada"),
    "heroine": RoleVoice("priyamvada", 0.5, 0.98),
    "mystery_female": RoleVoice("priyamvada", -1.0, 1.08),
    "spirit_female": RoleVoice("priyamvada", 0.8, 1.1, "0.8:0.7:80|160:0.3|0.18"),
}

# pace multiplier (above 1 is slower), semitones, level
EMOTIONS: dict[str, tuple[float, float, float]] = {
    "neutral": (1.0, 0.0, 1.0),
    "calm": (1.05, -0.2, 0.95),
    "suspense": (1.08, -0.4, 0.95),
    "mystery": (1.08, -0.4, 0.95),
    "whisper": (1.1, -0.3, 0.72),
    "sad": (1.12, -0.6, 0.9),
    "emotional": (1.06, 0.1, 0.97),
    "shocked": (0.95, 0.8, 1.08),
    "twist": (1.04, -0.6, 1.05),
    "angry": (0.93, 0.3, 1.1),
    "excited": (0.92, 0.6, 1.05),
    "scared": (0.95, 0.6, 1.0),
    "hopeful": (1.0, 0.3, 1.0),
    "realization": (1.05, 0.1, 1.0),
    "resolved": (1.04, 0.0, 1.0),
}


@dataclass(frozen=True)
class Timing:
    start: float
    end: float


@dataclass(frozen=True)
class AudioTrack:
    path: Path
    lines: list[Timing]
    duration: float


# --- voice models ---
_voices: dict[Path, Any] = {}
_voices_lock = threading.Lock()


def _model_file(name: str) -> str:
    return f"hi_IN-{name}-medium.onnx"


def ensure_voices(settings: Settings, client: httpx.Client | None = None) -> None:
    """Download any missing voice file. Safe to call at startup and before every render."""
    wanted = [(name, _model_file(name) + suffix) for name in sorted({r.name for r in ROLES.values()}) for suffix in (".json", "")]
    with _voices_lock:
        missing = [(name, file) for name, file in wanted if not (settings.voices_dir / file).exists()]
        if not missing:
            return
        own_client = client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60, connect=20))
        try:
            for name, file in missing:
                _download(own_client, VOICE_URL.format(name=name, file=file), settings.voices_dir / file)
        finally:
            if client is None:
                own_client.close()


def _download(client: httpx.Client, url: str, target: Path) -> None:
    try:
        with files.replacing(target) as temp:
            with client.stream("GET", url) as response:
                response.raise_for_status()
                with temp.open("wb") as out:
                    for chunk in response.iter_bytes(1 << 20):
                        out.write(chunk)
            size = temp.stat().st_size
            expected = response.headers.get("content-length")
            if expected and not response.headers.get("content-encoding") and size != int(expected):
                raise ffmpeg.MediaError(f"Voice file {target.name} arrived incomplete")
            if target.suffix == ".json":
                json.loads(temp.read_text(encoding="utf-8"))
    except (httpx.HTTPError, ValueError) as error:
        raise ffmpeg.MediaError(f"Could not download voice file {target.name}: {error}") from error


def _voice(path: Path) -> Any:
    from piper_tts import PiperVoice  # pulls in onnxruntime, which demo mode does not need

    with _voices_lock:
        if path not in _voices:
            _voices[path] = PiperVoice.load(path)
        return _voices[path]


# --- one line ---
def _speak(line: Line, target: Path, settings: Settings) -> None:
    from piper_tts import SynthesisConfig

    role = ROLES[line.voice_role]
    pace, semitones, _ = EMOTIONS[line.emotion]
    voice = _voice(settings.voices_dir / _model_file(role.name))
    pitch = 2 ** ((role.semitones + semitones) / 12)
    raw = target.with_name(f".raw-{target.name}")
    try:
        with wave.open(str(raw), "wb") as out:
            config = SynthesisConfig(length_scale=voice.config.length_scale * role.pace * pace, sentence_silence=0.14)
            voice.synthesize_wav(line.line, out, config)
        with wave.open(str(raw), "rb") as spoken:
            rate, frames = spoken.getframerate(), spoken.getnframes()
        if frames < rate * 0.1:
            raise ffmpeg.MediaError(f"The voice produced no sound for: {line.display[:60]}")
        filters = [
            f"asetrate={round(rate * pitch)}", f"aresample={RATE}", f"atempo={1 / pitch:.5f}",
            "highpass=f=80", "acompressor=threshold=0.12:ratio=3:attack=8:release=150",
        ]
        if role.echo:
            filters.append(f"aecho={role.echo}")
        ffmpeg.run(
            ["-i", str(raw), "-af", ",".join(filters), "-ar", str(RATE), "-ac", "1", "-c:a", "pcm_s16le", str(target)],
            settings.ffmpeg_timeout_seconds,
        )
    finally:
        raw.unlink(missing_ok=True)


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as source:
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype=np.int16)
        return samples.reshape(-1, source.getnchannels()).astype(np.float32) / 32768


def write_wav(path: Path, samples: np.ndarray) -> None:
    samples = samples.reshape(len(samples), -1)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(samples.shape[1])
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())


def _level(samples: np.ndarray, level: float) -> np.ndarray:
    """Trim silence and bring every line to the same loudness, so quiet voices are not lost."""
    loud = np.flatnonzero(np.abs(samples) > max(0.006, 0.02 * float(np.abs(samples).max())))
    if not len(loud):
        raise ffmpeg.MediaError("A voice line came out silent")
    pad = int(0.03 * RATE)
    samples = samples[max(0, loud[0] - pad): loud[-1] + pad].copy()
    active = samples[np.abs(samples) > 0.02]
    samples *= 0.11 * level / float(np.sqrt(np.mean((active if len(active) else samples) ** 2)))
    fade = min(int(0.006 * RATE), len(samples) // 2)
    samples[:fade] *= np.linspace(0, 1, fade)
    samples[-fade:] *= np.linspace(1, 0, fade)
    return samples


def _line_audio(line: Line, index: int, work: Path, settings: Settings) -> np.ndarray:
    path = work / f"line_{index}.wav"
    key = files.key_of("voice", settings.demo, line.line, line.voice_role, line.emotion)
    if not files.is_current(path, key):
        with files.replacing(path, key) as temp:
            if settings.demo:
                pace, semitones, _ = EMOTIONS[line.emotion]
                role = ROLES[line.voice_role]
                base = 205 if role.name == "priyamvada" else 122
                write_wav(temp, demo.hum(line.display, base * 2 ** ((role.semitones + semitones) / 12), pace * role.pace, RATE))
            else:
                _speak(line, temp, settings)
    return _level(read_wav(path)[:, 0], EMOTIONS[line.emotion][2])


# --- ambience ---
def _rain(length: int, rng: np.random.Generator) -> np.ndarray:
    """Noise shaped in the frequency domain is periodic, so a short block tiles without a seam."""
    block = RATE * 12
    freqs = np.fft.rfftfreq(block, 1 / RATE)
    shape = (freqs / (freqs + 350)) ** 2 / (1 + (freqs / 1800) ** 2) ** 0.75
    channels = []
    for _ in range(2):
        noise = np.fft.irfft(shape * np.exp(2j * np.pi * rng.random(len(freqs))), block)
        channels.append(np.resize(noise / np.sqrt(np.mean(noise**2)), length))
    gusts = 1 + 0.25 * np.sin(2 * np.pi * np.arange(length) / RATE / 7.3)
    return (np.stack(channels, 1) * gusts[:, None]).astype(np.float32)


def _pad(length: int, lift_at: float | None) -> np.ndarray:
    t = np.arange(length, dtype=np.float32) / RATE
    lift = np.zeros(length, np.float32) if lift_at is None else np.clip((t - lift_at) / 2.5, 0, 1)
    lift = lift * lift * (3 - 2 * lift)
    notes = [  # frequency, level
        (73.42, 0.9), (110.0, 0.7), (146.83, 0.8), (174.61, 0.62 * (1 - lift)), (185.0, 0.62 * lift),
        (220.0, 0.4), (293.66, 0.12 + 0.2 * lift), (440.0, 0.12 * lift),
    ]
    out = np.zeros((length, 2), np.float32)
    for index, (freq, level) in enumerate(notes):
        swell = level * (0.75 + 0.25 * np.sin(2 * np.pi * t / (6.1 + 1.3 * index) + index))
        for channel, detune in enumerate((0.9982, 1.0018)):
            phase = 2 * np.pi * freq * detune * t
            out[:, channel] += swell * (np.sin(phase) + 0.35 * np.sin(2 * phase + 0.6) + 0.14 * np.sin(3 * phase + 1.1))
    return out / float(np.sqrt(np.mean(out**2)))


def _boom(rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(RATE * 1.8)) / RATE
    phase = 2 * np.pi * np.cumsum(36 + 52 * np.exp(-9 * t)) / RATE
    # Saturation adds harmonics; phone speakers cannot play the fundamental.
    body = np.tanh(2.6 * np.sin(phase)) * np.exp(-2.8 * t)
    thump = np.convolve(rng.normal(size=len(t)), np.ones(90) / 9, "same") * np.exp(-30 * t)
    return (0.8 * body + 0.35 * thump).astype(np.float32) * np.minimum(1, t / 0.004)


def lift_time(part: PartSpec, lines: list[Timing]) -> float | None:
    """The pad turns major only in the last part, where the closing run of hopeful lines begins."""
    if part.part_number < part.total_parts:
        return None
    first = len(lines) - 1
    while first > 0 and part.dialogue[first - 1].emotion in HOPEFUL_EMOTIONS:
        first -= 1
    return lines[max(first, len(lines) // 2)].start


def _ambience(part: PartSpec, lines: list[Timing], length: int) -> np.ndarray:
    rng = np.random.default_rng(int(files.key_of(part.part_key)[:8], 16))
    seconds = length / RATE
    grid = np.arange(0, seconds + 0.02, 0.01)
    speaking = np.zeros(len(grid))
    for timing in lines:
        speaking[(grid > timing.start - 0.12) & (grid < timing.end + 0.1)] = 1
    window = np.hanning(33)
    speaking = np.convolve(speaking, window / window.sum(), "same")
    duck = np.interp(np.arange(length) / RATE, grid, 1 - 0.6 * speaking).astype(np.float32)[:, None]
    bed = (0.013 * _rain(length, rng) + 0.03 * _pad(length, lift_time(part, lines))) * duck
    for line, timing in zip(part.dialogue, lines, strict=True):
        if line.emotion in SHOCK_EMOTIONS:
            boom = _boom(rng)
            at = max(0, int((timing.start - 0.12) * RATE))
            boom = boom[: length - at]
            bed[at: at + len(boom)] += 0.3 * boom[:, None]
    fade = min(length, int(0.7 * RATE))
    bed[-fade:] *= np.linspace(1, 0, fade)[:, None]
    bed[: RATE // 10] *= np.linspace(0, 1, RATE // 10)[:, None]
    return bed


# --- whole track ---
def _gap(previous: Line, following: Line) -> float:
    if following.emotion in SHOCK_EMOTIONS:
        return 0.45
    return 0.14 if previous.speaker == following.speaker else 0.2


def _master(mix: Path, target: Path, settings: Settings) -> None:
    timeout = settings.ffmpeg_timeout_seconds
    report = ffmpeg.run(
        ["-i", str(mix), "-af", "loudnorm=I=-14:TP=-1.5:print_format=json", "-f", "null", "-"], timeout, loglevel="info"
    )
    found = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', report)
    if not found:
        raise ffmpeg.MediaError("Could not measure the loudness of the audio track")
    # A fixed gain and a limiter keep the ducking intact; loudnorm's dynamic mode would pump the ambience.
    gain = min(24.0, -14.2 - float(found[1]))
    ffmpeg.run(
        ["-i", str(mix), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.82:attack=4:release=60:level=0",
         "-ar", str(RATE), "-ac", "2", "-c:a", "pcm_s16le", str(target)],
        timeout,
    )


def build_audio(part: PartSpec, work: Path, settings: Settings, emit: Emit) -> AudioTrack:
    if not settings.demo:
        if any(not (settings.voices_dir / (_model_file(ROLES[line.voice_role].name) + s)).exists()
               for line in part.dialogue for s in ("", ".json")):
            emit("voice", "working", "Downloading the Hindi voices")
        ensure_voices(settings)

    spoken: list[np.ndarray] = []
    for index, line in enumerate(part.dialogue):
        emit("voice", "working", f"Voicing line {index + 1} of {len(part.dialogue)}")
        spoken.append(_line_audio(line, index, work, settings))

    lines: list[Timing] = []
    cursor = LEAD_IN
    for index, samples in enumerate(spoken):
        if index:
            cursor += _gap(part.dialogue[index - 1], part.dialogue[index])
        lines.append(Timing(cursor, cursor + len(samples) / RATE))
        cursor = lines[-1].end
    duration = cursor + CARD_DELAY + (CARD_SECONDS if part.moral_line.strip() else 0.7)

    path = work / "audio.wav"
    key = files.key_of("mix", [(line.start, line.end) for line in lines], [files.stored_key(work / f"line_{i}.wav") for i in range(len(lines))])
    if not files.is_current(path, key):
        emit("voice", "working", "Mixing voices with rain and music")
        mix = _ambience(part, lines, int(duration * RATE))
        for timing, samples in zip(lines, spoken, strict=True):
            at = int(timing.start * RATE)
            mix[at: at + len(samples)] += samples[:, None]
        with files.replacing(path, key) as temp:
            raw = work / ".mix.wav"
            try:
                write_wav(raw, mix)
                _master(raw, temp, settings)
            finally:
                raw.unlink(missing_ok=True)
    emit("voice", "done", f"Voiced {len(lines)} lines, {duration:.0f} seconds in all")
    return AudioTrack(path, lines, duration)
