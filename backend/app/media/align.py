"""Finds the moment every word is spoken, whoever speaks.

Piper reads the same words once more. For its own reading it can say when each word starts, and laying the two readings over each other
(dynamic time warping) carries those times over to the voice in the video.
"""
from dataclasses import dataclass

import numpy as np

from ..config import Settings
from . import piper_voice
from .ffmpeg import MediaError

RATE = 16_000
STEP = 160  # samples between two frames: 10 ms
WINDOW = 400
BANDS = 26
GAP = 0.35  # seconds of silence between two lines of the comparison reading
PUNCTUATION = set(" ,.?!;:।-—…\"'")


@dataclass(frozen=True)
class Alignment:
    words: list[list[tuple[float, float]]]  # for each line, when each of its words starts and ends
    distance: list[float]  # for each line, how far the voice is from the words it should say. Above BAD they differ
    pace: list[float]  # for each line, its length against the comparison reading


def resample(samples: np.ndarray, rate: int, wanted: int) -> np.ndarray:
    if rate == wanted:
        return samples
    length = int(len(samples) * wanted / rate)
    spectrum = np.fft.rfft(samples)
    bins = length // 2 + 1
    return np.fft.irfft(spectrum[:bins] if bins <= len(spectrum) else np.pad(spectrum, (0, bins - len(spectrum))), length) * (length / len(samples))


def _bands() -> np.ndarray:
    def mel(f): return 2595 * np.log10(1 + f / 700)
    points = 700 * (10 ** (np.linspace(mel(80), mel(7600), BANDS + 2) / 2595) - 1)
    f = np.fft.rfftfreq(512, 1 / RATE)
    return np.array([np.clip(np.minimum((f - a) / (b - a), (c - f) / (c - b)), 0, None) for a, b, c in zip(points, points[1:], points[2:], strict=False)])


def _features(samples: np.ndarray) -> np.ndarray:
    """The sound of every 10 ms, without what makes one speaker different from another."""
    x = np.pad(np.append(samples[0], samples[1:] - 0.97 * samples[:-1]), WINDOW // 2)
    frames = np.lib.stride_tricks.sliding_window_view(x, WINDOW)[::STEP] * np.hanning(WINDOW)
    power = np.abs(np.fft.rfft(frames, 512)) ** 2
    shape = np.log(power @ _bands().T + 1e-8) @ np.cos(np.pi / BANDS * (np.arange(BANDS) + 0.5)[:, None] * np.arange(1, 13))
    loud = np.log(power.sum(1) + 1e-8)
    loud -= np.percentile(loud, 95)
    speech = loud > -9
    shape = (shape - shape[speech].mean(0)) / shape[speech].std(0)
    shape[~speech] *= 0.3
    return np.column_stack([shape, np.clip(loud / 4, -3, 1) * 2.5])


def _path(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The cheapest way to lay a over b, as pairs of frames, and the distance at each pair."""
    n, m = len(a), len(b)
    cost = np.sqrt(np.maximum((a**2).sum(1)[:, None] + (b**2).sum(1) - 2 * a @ b.T, 0)).astype(np.float32)
    total = np.full((n + 1, m + 1), np.inf, np.float32)
    total[0, 0] = 0
    came = np.zeros((n + 1, m + 1), np.int8)
    for diagonal in range(2, n + m + 1):  # one diagonal at a time, because its cells don't depend on each other
        i = np.arange(max(1, diagonal - m), min(n, diagonal - 1) + 1)
        j = diagonal - i
        here = cost[i - 1, j - 1]
        ways = np.stack([total[i - 1, j - 1] + here, total[i - 1, j] + here * 0.9 + 0.18, total[i, j - 1] + here * 0.9 + 0.18])
        best = ways.argmin(0)
        total[i, j] = ways[best, np.arange(len(i))]
        came[i, j] = best
    i, j, pairs = n, m, []
    while i > 0 and j > 0:
        pairs.append((i - 1, j - 1))
        step = came[i, j]
        i, j = i - (step != 2), j - (step != 1)
    path = np.array(pairs[::-1])
    return path, cost[path[:, 0], path[:, 1]]


def align(samples: np.ndarray, rate: int, lines: list[str], settings: Settings) -> Alignment:
    reading, reading_rate, times = piper_voice.read_with_times(lines, GAP, settings)
    known, heard = _features(resample(reading, reading_rate, RATE)), _features(resample(samples, rate, RATE))
    path, distance = _path(known, heard)
    if len(path) < 2:
        raise MediaError("The voice is too short to follow")

    def at(seconds: float, side: str) -> float:
        frame = min(max(round(seconds * RATE / STEP), 0), len(known) - 1)
        place = np.searchsorted(path[:, 0], frame, side)
        return float(path[min(place, len(path) - 1) if side == "left" else max(place - 1, 0), 1]) * STEP / RATE

    words, off, pace = [], [], []
    for line in times:
        spoken = [(at(start, "left"), at(end, "right")) for start, end in line]
        spoken = [(start, max(end, start + 0.03)) for start, end in spoken]
        words.append(spoken)
        first, last = (round(t * RATE / STEP) for t in (line[0][0], line[-1][1]))
        off.append(float(distance[(path[:, 0] >= first) & (path[:, 0] <= last)].mean()))
        pace.append((spoken[-1][1] - spoken[0][0]) / (line[-1][1] - line[0][0]))
    return Alignment(words, off, pace)
