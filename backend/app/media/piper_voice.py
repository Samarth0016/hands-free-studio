"""A Hindi voice that runs on the CPU, offline after the first download: Piper.

It takes over when Gemini can't read, and its own word times are the ruler for every other voice. Piper reads every line in one neutral
way. The feeling is added in two places. Piper itself sets the pace, because a natural slow reading sounds better than a stretched one.
Then Praat redraws the melody of the line, which moves the pitch without touching the vowels.
"""
import json
import threading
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
URL = "https://huggingface.co/rhasspy/piper-voices/resolve/{revision}/hi/hi_IN/pratham/medium/{file}"
MODEL = "hi_IN-pratham-medium.onnx"
RATE = 22_050
SPAN = 7.0  # semitones around the middle of the voice. Further out the voice starts to crack.
_lock = threading.Lock()


@dataclass(frozen=True)
class Feeling:
    pace: float  # above 1 is slower. Below 0.92 the voice loses consonants
    pitch: float  # semitones
    melody: float  # how far the voice moves up and down; below 1 is flat
    glide: float  # semitones the voice climbs or falls over the line
    pauses: float  # length of the pauses inside the line
    edge: float = 0.0  # brighter and harder above 0


# By how the line ends.
FEELINGS = {"?": Feeling(pace=1.06, pitch=-0.4, melody=1.35, glide=1.4, pauses=1.3), "!": Feeling(pace=0.92, pitch=2.8, melody=1.75, glide=1.0, pauses=0.65, edge=0.4)}
PLAIN = Feeling(pace=1.02, pitch=1.3, melody=1.35, glide=0.8, pauses=1.1)


# --- the model ---
def ready(settings: Settings) -> bool:
    return all((settings.voices_dir / file).exists() for file in (f"{MODEL}.json", MODEL))


def ensure(settings: Settings, client: httpx.Client | None = None) -> None:
    """Download any missing file. Safe to call at startup and before every reading."""
    with _lock:
        if ready(settings):
            return
        with client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60, connect=20)) as http:
            for file in (f"{MODEL}.json", MODEL):
                if not (settings.voices_dir / file).exists():
                    _download(http, URL.format(revision=REVISION, file=file), settings.voices_dir / file)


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


@lru_cache(maxsize=1)
def _model(path: Path) -> Any:
    from piper_tts import PiperVoice

    return PiperVoice.load(path, include_alignments=True)


# --- reading ---
def tell(line: str, settings: Settings) -> np.ndarray:
    """One line with feeling."""
    feeling = FEELINGS.get(line.strip()[-1:], PLAIN)
    samples = _sing(_stretch_pauses(_read(line, feeling, settings), feeling.pauses), feeling)
    if feeling.edge:
        samples = _colour(samples, feeling.edge)
    peak = float(np.abs(samples).max()) if len(samples) else 0.0
    if not np.isfinite(peak) or peak == 0:
        raise MediaError(f"The voice came out silent for: {line[:60]}")
    return samples * 0.95 / peak


def _read(text: str, feeling: Feeling, settings: Settings) -> np.ndarray:
    from piper_tts import SynthesisConfig

    with _lock:
        voice = _model(settings.voices_dir / MODEL)
        chunks = [c.audio_float_array for c in voice.synthesize(text, SynthesisConfig(length_scale=voice.config.length_scale * feeling.pace))]
    if not chunks:
        raise MediaError(f"The voice can't say this line: {text[:60]}")
    gap = np.zeros(int(0.16 * RATE), np.float32)
    return np.concatenate([part for chunk in chunks for part in (chunk, gap)][:-1]).astype(np.float64)


def read_with_times(lines: list[str], gap: float, settings: Settings) -> tuple[np.ndarray, int, list[list[tuple[float, float]]]]:
    """A plain reading of all lines, and when each word in it starts and ends."""
    from piper_tts import SynthesisConfig

    with _lock:
        voice = _model(settings.voices_dir / MODEL)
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


# --- feeling ---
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


def _sing(samples: np.ndarray, feeling: Feeling) -> np.ndarray:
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
    drawn = SPAN * np.tanh(drawn / SPAN) + feeling.pitch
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
