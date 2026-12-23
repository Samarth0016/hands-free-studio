"""Hindi voices: Piper on the CPU, offline after the first download.

Piper reads every line in one neutral way. The feeling is added in two places. Piper itself sets the pace, because a natural slow reading
sounds better than a stretched one. Then Praat redraws the melody of the line, which moves the pitch without touching the vowels.
"""
import json
import threading
import wave
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from ..config import Settings
from .ffmpeg import MediaError
from .files import replacing

REVISION = "97f2183611472245675bc257b5849a85ad0e853e"  # of rhasspy/piper-voices
URL = "https://huggingface.co/rhasspy/piper-voices/resolve/{revision}/hi/hi_IN/{name}/medium/{file}"
SPEAKERS = ("pratham", "rohan", "priyamvada")
RATE = 22_050
SPAN = 7.0  # semitones around the middle of the voice. Further out the voice starts to crack.
_lock = threading.Lock()


@dataclass(frozen=True)
class Speaker:
    name: str
    size: float = 1.0  # below 1 is a bigger body: deeper vowels and a lower voice
    pitch: float = 0.0  # semitones
    pace: float = 1.0  # above 1 is slower


@dataclass(frozen=True)
class Feeling:
    pace: float = 1.0  # above 1 is slower
    pitch: float = 0.0  # semitones
    melody: float = 1.0  # how far the voice moves up and down; below 1 is flat
    glide: float = 0.0  # semitones the voice climbs or falls over the line
    tremble: float = 0.0  # semitones the voice shakes
    pauses: float = 1.0  # length of the pauses inside the line
    breath: float = 0.0  # 0 is a full voice, 1 a pure whisper
    edge: float = 0.0  # brighter and harder above 0, softer below
    level: float = 1.0


FEELINGS: dict[str, Feeling] = {
    "neutral": Feeling(),
    "calm": Feeling(pace=1.1, pitch=-0.8, melody=0.8, pauses=1.4, edge=-0.3, level=0.95),
    "suspense": Feeling(pace=1.16, pitch=-1.5, melody=0.65, pauses=2.0, breath=0.2, level=0.92),
    "mystery": Feeling(pace=1.13, pitch=-0.9, melody=1.2, glide=1.2, pauses=1.8, breath=0.15, level=0.94),
    "whisper": Feeling(pace=1.12, pitch=-1.0, melody=0.7, pauses=1.4, breath=0.6, level=0.72),
    "sad": Feeling(pace=1.22, pitch=-1.8, melody=0.6, glide=-2.4, tremble=0.15, pauses=1.8, breath=0.12, edge=-0.6, level=0.88),
    "emotional": Feeling(pace=1.13, pitch=0.8, melody=1.4, glide=-1.2, tremble=0.35, pauses=1.7, breath=0.12, level=0.97),
    "shocked": Feeling(pace=0.97, pitch=3.0, melody=1.7, glide=2.0, pauses=1.4, edge=0.4, level=1.08),
    "twist": Feeling(pace=1.2, pitch=-1.2, melody=1.35, glide=-1.4, pauses=2.3, level=1.04),
    "angry": Feeling(pace=0.94, pitch=1.6, melody=1.65, glide=-1.6, pauses=0.65, edge=0.6, level=1.12),
    "excited": Feeling(pace=0.92, pitch=2.8, melody=1.75, glide=1.0, pauses=0.65, edge=0.4, level=1.07),
    "scared": Feeling(pace=0.95, pitch=2.8, melody=1.1, glide=1.2, tremble=0.5, pauses=1.4, breath=0.22, level=0.98),
    "hopeful": Feeling(pace=1.02, pitch=1.3, melody=1.35, glide=1.6, pauses=1.1),
    "realization": Feeling(pace=1.16, pitch=0.4, melody=1.3, glide=1.2, pauses=2.0),
    "resolved": Feeling(pace=1.08, pitch=-0.6, melody=1.05, glide=-1.4, pauses=1.4),
}


# --- the models ---
def _files() -> list[tuple[str, str]]:
    return [(name, f"hi_IN-{name}-medium.onnx{suffix}") for name in SPEAKERS for suffix in (".json", "")]


def ready(settings: Settings) -> bool:
    return all((settings.voices_dir / file).exists() for _, file in _files())


def ensure(settings: Settings, client: httpx.Client | None = None) -> None:
    """Download any missing file. Safe to call at startup and before every render."""
    with _lock:
        if ready(settings):
            return
        with client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60, connect=20)) as http:
            for name, file in _files():
                if not (settings.voices_dir / file).exists():
                    _download(http, URL.format(revision=REVISION, name=name, file=file), settings.voices_dir / file)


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
            if target.suffix == ".json":
                json.loads(temp.read_text(encoding="utf-8"))
    except (httpx.HTTPError, ValueError) as error:
        raise MediaError(f"Could not download voice file {target.name}: {error}") from error


@lru_cache(maxsize=len(SPEAKERS))
def _model(path: Path) -> Any:
    from piper_tts import PiperVoice

    return PiperVoice.load(path, include_alignments=True)


# --- one line ---
def speak(text: str, speaker: Speaker, feeling: Feeling, target: Path, settings: Settings) -> None:
    samples = _read(text, speaker, feeling, settings)
    samples = _stretch_pauses(samples, feeling.pauses)
    samples = _sing(samples, speaker, feeling)
    if feeling.breath:
        samples = _breathe(samples, feeling.breath)
    if feeling.edge:
        samples = _colour(samples, feeling.edge)
    peak = float(np.abs(samples).max()) if len(samples) else 0.0
    if not np.isfinite(peak) or peak == 0:
        raise MediaError(f"The voice came out silent for: {text[:60]}")
    with wave.open(str(target), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((samples * 0.95 / peak * 32767).astype(np.int16).tobytes())


def _read(text: str, speaker: Speaker, feeling: Feeling, settings: Settings) -> np.ndarray:
    """Piper's own reading, with a body size. Playing it back slower makes the body bigger, so Piper reads that much faster."""
    from piper_tts import SynthesisConfig

    with _lock:
        voice = _model(settings.voices_dir / f"hi_IN-{speaker.name}-medium.onnx")
        scale = voice.config.length_scale * speaker.pace * feeling.pace * speaker.size
        chunks = [c.audio_float_array for c in voice.synthesize(text, SynthesisConfig(length_scale=scale))]
    if not chunks:
        raise MediaError(f"The voice can't say this line: {text[:60]}")
    gap = np.zeros(int(0.16 * RATE), np.float32)
    samples = np.concatenate([part for chunk in chunks for part in (chunk, gap)][:-1])
    if speaker.size != 1:
        length = int(len(samples) / speaker.size)
        samples = np.fft.irfft(np.fft.rfft(samples), length) * (length / len(samples))
    return samples.astype(np.float64)


def read_with_times(lines: list[str], gap: float, settings: Settings) -> tuple[np.ndarray, int, list[list[tuple[float, float]]]]:
    """A plain reading of all lines, and when each word in it starts and ends."""
    from piper_tts import SynthesisConfig

    with _lock:
        voice = _model(settings.voices_dir / f"hi_IN-{SPEAKERS[0]}-medium.onnx")
        ids_of, rate = voice.config.phoneme_id_map, voice.config.sample_rate
        config = SynthesisConfig(noise_scale=0.4, noise_w_scale=0.0)
        silence, sound, times, at = np.zeros(int(gap * rate), np.float32), [], [], 0.0
        for line in lines:
            ids, owners = [*ids_of["^"], *ids_of["_"]], [-1] * (len(ids_of["^"]) + len(ids_of["_"]))
            for number, word in enumerate(line.split()):
                phonemes = [p for sentence in voice.phonemize(word) for p in sentence]
                for phoneme in [*([" "] if number else []), *phonemes]:
                    if phoneme in ids_of:
                        new = [*ids_of[phoneme], *ids_of["_"]]
                        ids += new
                        owners += [-1 if phoneme in " ,.?!;:" else number] * len(new)
            audio, lengths = voice.phoneme_ids_to_audio([*ids, *ids_of["$"]], config, include_alignments=True)
            edges, owner = at + np.concatenate([[0], np.cumsum(lengths)]) / rate, np.array(owners)
            spoken: list[tuple[float, float]] = []
            for number in range(len(line.split())):
                mine = np.flatnonzero(owner == number)
                # A lone sign has no sound of its own and passes together with the word before it.
                before = spoken[-1][1] if spoken else float(edges[0])
                spoken.append((float(edges[mine[0]]), float(edges[mine[-1] + 1])) if len(mine) else (before, before))
            times.append(spoken)
            sound += [audio / max(float(np.abs(audio).max()), 1e-6) * 0.7, silence]
            at += (len(audio) + len(silence)) / rate
    return np.concatenate(sound).astype(np.float64), rate, times


def _stretch_pauses(samples: np.ndarray, factor: float) -> np.ndarray:
    """Pauses carry a lot of the feeling. Only real silences between words are changed."""
    if factor == 1:
        return samples
    hop = RATE // 100
    frames = len(samples) // hop
    level = np.sqrt((samples[: frames * hop].reshape(frames, hop) ** 2).mean(1))
    quiet = level < max(0.004, 0.03 * float(np.percentile(level, 95)))
    edges = np.flatnonzero(np.diff(np.concatenate([[0], quiet.astype(int), [0]])))
    pieces, last = [], 0
    for start, end in zip(edges[::2], edges[1::2], strict=True):
        if start == 0 or end == frames or end - start < 7:  # shorter gaps belong to a consonant
            continue
        middle = (start + end) // 2 * hop
        extra = int((factor - 1) * (end - start) * hop)
        if extra > 0:
            pieces += [samples[last:middle], np.zeros(min(extra, RATE // 2))]
            last = middle
        else:
            pieces.append(samples[last:middle + extra // 2])
            last = middle - extra // 2
    return np.concatenate([*pieces, samples[last:]])


def _sing(samples: np.ndarray, speaker: Speaker, feeling: Feeling) -> np.ndarray:
    """Redraw the melody of the line. Praat moves each pitch period, so the vowels keep their colour."""
    import parselmouth
    from parselmouth.praat import call

    sound = parselmouth.Sound(samples, RATE)
    heard = sound.to_pitch(pitch_floor=65, pitch_ceiling=420).selected_array["frequency"]
    if not (heard > 0).any():
        return samples
    middle = float(np.median(heard[heard > 0]))
    line = call(sound, "To Manipulation", 0.01, max(50, middle * 0.55), middle * 2.1)
    tier = call(line, "Extract pitch tier")
    count = call(tier, "Get number of points")
    if count < 2:
        return samples
    times = np.array([call(tier, "Get time from index", i) for i in range(1, count + 1)])
    tones = 12 * np.log2(np.array([call(tier, "Get value at index", i) for i in range(1, count + 1)]) / middle)
    tones = _without_jumps(tones)
    through = (times - times[0]) / max(times[-1] - times[0], 0.1)
    drawn = tones * feeling.melody + feeling.glide * (through - 0.5)
    # A shaking voice is never quite regular.
    drawn += feeling.tremble * np.sin(2 * np.pi * 5.6 * times + 1.5 * np.sin(2 * np.pi * 0.9 * times))
    drawn = SPAN * np.tanh(drawn / SPAN) + speaker.pitch + feeling.pitch
    new = call("Create PitchTier", "melody", 0, sound.duration)
    for when, tone in zip(times, drawn, strict=True):
        call(new, "Add point", float(when), float(middle * 2 ** (tone / 12)))
    call([new, line], "Replace pitch tier")
    return call(line, "Get resynthesis (overlap-add)").values[0]


def _without_jumps(tones: np.ndarray) -> np.ndarray:
    """Praat sometimes hears a tone an octave off. Such a jump would be audible as a crack."""
    padded = np.pad(tones, 4, mode="edge")
    around = np.median(np.lib.stride_tricks.sliding_window_view(padded, 9), axis=1)
    return np.where(np.abs(tones - around) > 4, around, tones)


def _breathe(samples: np.ndarray, amount: float) -> np.ndarray:
    """Swap part of the tone for breath of the same shape, as in a whisper."""
    size, hop = 512, 128
    window = np.hanning(size + 1)[:-1]
    padded = np.pad(samples, size)
    breath, weight = np.zeros(len(padded)), np.zeros(len(padded))
    rng = np.random.default_rng(len(samples))
    for start in range(0, len(padded) - size, hop):
        spectrum = np.abs(np.fft.rfft(padded[start:start + size] * window))
        smooth = np.convolve(np.pad(spectrum, 4, mode="edge"), np.ones(9) / 9, "valid")  # hides the single harmonics
        turned = np.fft.irfft(smooth * np.exp(2j * np.pi * rng.random(len(smooth))), size) * window
        breath[start:start + size] += turned
        weight[start:start + size] += window**2
    breath = (breath / np.maximum(weight, 1e-3))[size:-size]
    breath = np.diff(breath, prepend=0) * 0.7 + breath * 0.3  # a whisper has little bass
    loud = np.sqrt((samples**2).mean() / max((breath**2).mean(), 1e-12))
    return samples * (1 - amount) + breath * loud * amount * 0.7


def _colour(samples: np.ndarray, edge: float) -> np.ndarray:
    """Effort makes a voice brighter and rougher; tiredness makes it dull."""
    spectrum = np.fft.rfft(samples)
    octaves = np.log2(np.maximum(np.fft.rfftfreq(len(samples), 1 / RATE), 50) / 1000)
    shaped = np.fft.irfft(spectrum * 10 ** (np.clip(octaves, -1, 2) * 3.5 * edge / 20), len(samples))
    if edge > 0:
        drive = 1 + 1.5 * edge
        peak = max(float(np.abs(shaped).max()), 1e-6)
        shaped = np.tanh(shaped / peak * drive) * peak
    return shaped
