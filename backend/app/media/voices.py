"""Voice worker: spoken lines, synthesised ambience and the mastered audio track."""
import re
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..config import Settings
from ..schemas import Line, PartSpec
from . import demo, ffmpeg, files, gemini_voice, kokoro_voice

Emit = Callable[[str, str, str], None]

RATE = 48_000
LEAD_IN = 0.15
CARD_SECONDS = 2.6
CARD_DELAY = 0.3
SHOCK_EMOTIONS = {"shocked", "twist"}
HOPEFUL_EMOTIONS = {"hopeful", "realization", "resolved", "calm", "emotional"}


@dataclass(frozen=True)
class RoleVoice:
    """Built-in voice, as a blend of Kokoro speakers. Blending gives a new voice without the damage of pitch shifting."""
    blend: dict[str, float]
    pace: float = 1.0  # above 1 is slower
    echo: str = ""
    gemini: str = ""


ROLES: dict[str, RoleVoice] = {
    "narrator": RoleVoice({"hm_psi": 1}, gemini="Charon"),
    "elder": RoleVoice({"hm_psi": 0.6, "bm_george": 0.4}, 1.1, gemini="Schedar"),
    "villain": RoleVoice({"hm_omega": 0.6, "am_onyx": 0.4}, 1.06, gemini="Algenib"),
    "spirit": RoleVoice({"hm_psi": 1}, 1.08, "0.8:0.7:70|140:0.28|0.16", gemini="Enceladus"),
    "male": RoleVoice({"hm_omega": 0.65, "am_michael": 0.35}, gemini="Iapetus"),
    "hero": RoleVoice({"hm_omega": 1}, gemini="Puck"),
    "female": RoleVoice({"hf_beta": 1}, gemini="Sulafat"),
    "heroine": RoleVoice({"hf_alpha": 1}, gemini="Leda"),
    "mystery_female": RoleVoice({"hf_beta": 0.65, "af_nicole": 0.35}, 1.05, gemini="Vindemiatrix"),
    "spirit_female": RoleVoice({"hf_alpha": 1}, 1.08, "0.8:0.7:80|160:0.3|0.18", gemini="Achernar"),
}

# pace (above 1 is slower), level, and how an acting voice should say it
EMOTIONS: dict[str, tuple[float, float, str]] = {
    "neutral": (1.0, 1.0, "natural and conversational"),
    "calm": (1.05, 0.95, "calm and gentle"),
    "suspense": (1.06, 0.95, "low and tense, holding something back"),
    "mystery": (1.06, 0.95, "quiet and intriguing"),
    "whisper": (1.08, 0.75, "a close whisper"),
    "sad": (1.08, 0.92, "sad, voice heavy"),
    "emotional": (1.05, 0.97, "full of feeling, close to tears"),
    "shocked": (0.97, 1.06, "shocked, breath caught"),
    "twist": (1.04, 1.04, "slow and weighty, revealing a secret"),
    "angry": (0.95, 1.08, "angry but controlled"),
    "excited": (0.94, 1.05, "excited and quick"),
    "scared": (0.97, 1.0, "frightened and urgent"),
    "hopeful": (1.0, 1.0, "warm and hopeful"),
    "realization": (1.05, 1.0, "slowly understanding"),
    "resolved": (1.04, 1.0, "at peace, warm"),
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


# --- one line ---
def _speak(line: Line, target: Path, settings: Settings, use_gemini: bool) -> None:
    role = ROLES[line.voice_role]
    pace, _, style = EMOTIONS[line.emotion]
    raw = target.with_name(f".raw-{target.name}")
    try:
        if use_gemini:
            raw.write_bytes(gemini_voice.speak(line.line, role.gemini, style, settings))
        else:
            kokoro_voice.speak(line.line, role.blend, 0.95 / (role.pace * pace), raw, settings)
        with wave.open(str(raw), "rb") as spoken:
            if spoken.getnframes() < spoken.getframerate() * 0.1:
                raise ffmpeg.MediaError(f"The voice produced no sound for: {line.display[:60]}")
        filters = [f"aresample={RATE}:filter_size=64", "highpass=f=70", "acompressor=threshold=0.25:ratio=2:attack=15:release=200"]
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
    loud = np.flatnonzero(np.abs(samples) > max(0.003, 0.01 * float(np.abs(samples).max())))
    if not len(loud):
        raise ffmpeg.MediaError("A voice line came out silent")
    pad = int(0.06 * RATE)  # Hindi lines often end on a soft vowel, so leave it room
    samples = samples[max(0, loud[0] - pad): loud[-1] + pad].copy()
    active = samples[np.abs(samples) > 0.02]
    samples *= 0.11 * level / float(np.sqrt(np.mean((active if len(active) else samples) ** 2)))
    fade = min(int(0.012 * RATE), len(samples) // 2)
    samples[:fade] *= np.linspace(0, 1, fade)
    samples[-fade:] *= np.linspace(1, 0, fade)
    return samples


def _speak_all(part: PartSpec, work: Path, settings: Settings, emit: Emit, engine: str) -> list[np.ndarray]:
    spoken = []
    for index, line in enumerate(part.dialogue):
        emit("voice", "working", f"Voicing line {index + 1} of {len(part.dialogue)}")
        path = work / f"line_{index}.wav"
        key = files.key_of("voice 2", engine, line.line, line.voice_role, line.emotion)
        if not files.is_current(path, key):
            with files.replacing(path, key) as temp:
                if engine == "hum":
                    base = 205 if any(name[1] == "f" for name in ROLES[line.voice_role].blend) else 122
                    write_wav(temp, demo.hum(line.display, base, EMOTIONS[line.emotion][0], RATE))
                else:
                    _speak(line, temp, settings, engine == "gemini")
        spoken.append(_level(read_wav(path)[:, 0], EMOTIONS[line.emotion][1]))
    return spoken


def _voices(part: PartSpec, work: Path, settings: Settings, emit: Emit) -> list[np.ndarray]:
    """Gemini when there is a key, else the built-in voices. One story never mixes the two on purpose."""
    built_in = work.parent / "built-in-voices"
    if settings.gemini_voices and settings.gemini_api_key and not settings.demo and not built_in.exists():
        try:
            return _speak_all(part, work, settings, emit, "gemini")
        except Exception as error:  # noqa: BLE001 - whatever goes wrong there, the built-in voices can do the job
            emit("voice", "warn", f"Gemini could not voice this story, using the built-in voices: {str(error)[:200]}")
            built_in.touch()
    if not kokoro_voice.ready(settings):
        emit("voice", "working", "Downloading the Hindi voices, about 330 MB, only once")
    try:
        kokoro_voice.ensure(settings)
    except ffmpeg.MediaError as error:
        if not settings.demo:
            raise
        emit("voice", "warn", f"This demo has a hum instead of voices: {error}")
        return _speak_all(part, work, settings, emit, "hum")
    return _speak_all(part, work, settings, emit, "kokoro")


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
    bed = (0.008 * _rain(length, rng) + 0.03 * _pad(length, lift_time(part, lines))) * duck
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
        return 0.5
    return 0.22 if previous.speaker == following.speaker else 0.3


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
    spoken = _voices(part, work, settings, emit)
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
