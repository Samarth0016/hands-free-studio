"""The soundtrack: the narrator in front, the effects of the scenes around it, and quiet music underneath."""
import json
import subprocess
from pathlib import Path

import numpy as np

from ..config import Settings
from . import sound
from .ffmpeg import MediaError

RATE = sound.RATE
LOUDNESS = "loudnorm=I=-14:TP=-1.2:LRA=11"  # what YouTube plays at
MOST = 7  # effects in one scene; more is noise
# A little less boom, a little more edge, and the quiet words closer to the loud ones.
VOICE = "highpass=f=70,equalizer=f=220:t=q:w=1:g=-1.5,equalizer=f=3400:t=q:w=1.1:g=2,acompressor=threshold=-20dB:ratio=2.6:attack=6:release=120:makeup=2"


def soundtrack(voice: Path, beats: list[dict], sounds: list[list[dict]], mood: str, target: Path, settings: Settings) -> None:
    """beats are the scenes with their start and end, sounds the effects of each, with times that count from the start of the scene."""
    length = int(round(beats[-1]["end"] * RATE))
    speech = _voice(voice, length, settings)
    effects = np.zeros((2, length))
    seed = 0
    for number, (beat, wanted) in enumerate(zip(beats, sounds, strict=True)):
        events = [(beat["start"] + s["at"], s["name"], s["seconds"], s["level"], s["pan"]) for s in wanted[:MOST] if s["name"] in sound.SOUNDS]
        if number and not any(at < beat["start"] + 0.25 for at, *_ in events):
            events.append((beat["start"] - 0.14, "whoosh", 0, 0.45, 0.3 if number % 2 else -0.3))  # every cut is heard
        for at, name, seconds, level, pan in events:
            seed += 1
            noise = sound.make(name, min(seconds, 20), seed) * level
            begin = max(0, int(at * RATE))
            noise = noise[:length - begin]
            effects[0, begin:begin + len(noise)] += noise * min(1, 1 - pan)
            effects[1, begin:begin + len(noise)] += noise * min(1, 1 + pan)
    music = sound.music(length / RATE + 0.1, mood, len(beats))[:, :length] * 0.17
    talking = _talking(speech)
    mixed = np.tanh(0.95 * (speech + 0.72 * (music * (1 - 0.5 * talking) + effects * (1 - 0.35 * talking))))
    _finish(mixed, target, settings)


def _voice(path: Path, length: int, settings: Settings) -> np.ndarray:
    raw = _pipe(["-i", str(path), "-af", VOICE, "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"], None, settings)
    samples = np.frombuffer(raw, np.float32)[:length].astype(np.float64)
    speech = np.pad(samples, (0, length - len(samples)))
    loud = np.abs(speech[np.abs(speech) > 0.01])
    if not len(loud):
        raise MediaError("The voice is silent")
    return speech * 0.3 / np.percentile(loud, 95)


def _talking(speech: np.ndarray) -> np.ndarray:
    """1 while the narrator speaks, sinking to 0 in the pauses. Music and effects step back by this much."""
    step, window = RATE // 100, int(0.03 * RATE)
    level = np.sqrt(np.convolve(speech**2, np.ones(window) / window, "same"))[::step]
    out, held = np.zeros(len(level)), 0.0
    for i, now in enumerate(np.clip(level / 0.12, 0, 1)):
        held = now if now > held else held * 0.965
        out[i] = held
    return np.interp(np.arange(len(speech)), np.arange(len(out)) * step, out)


def _finish(mixed: np.ndarray, target: Path, settings: Settings) -> None:
    raw = mixed.T.astype(np.float32).tobytes()
    source = ["-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-"]
    heard = _pipe([*source, "-af", f"{LOUDNESS}:print_format=json", "-f", "null", "-"], raw, settings, report=True).decode()
    m = json.loads(heard[heard.rindex("{"):heard.rindex("}") + 1])
    exact = (f"{LOUDNESS}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
             f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    _pipe([*source, "-af", exact, "-ar", str(RATE), str(target)], raw, settings)


def _pipe(args: list[str], data: bytes | None, settings: Settings, report: bool = False) -> bytes:
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-loglevel", "info" if report else "error", *args], input=data,
                          capture_output=True, timeout=settings.ffmpeg_timeout_seconds)
    if done.returncode:
        raise MediaError(f"ffmpeg failed: {done.stderr.decode(errors='replace').strip()[-600:]}")
    return done.stderr if report else done.stdout
