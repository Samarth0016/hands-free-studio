"""Every sound in a reel except the voice. All of it is made here from noise and sine waves, so nothing has to be licensed."""
from __future__ import annotations

import numpy as np

RATE = 48000


def _noise(n: int, rng: np.random.Generator, low: float, high: float, tilt: float = 0.0) -> np.ndarray:
    """Noise between two frequencies. A negative tilt makes it darker."""
    size = max(n, 2048)
    spectrum = np.fft.rfft(rng.standard_normal(size))
    f = np.fft.rfftfreq(size, 1 / RATE)
    f[0] = 1.0
    shape = 1 / np.sqrt(1 + (low / f) ** 6) / np.sqrt(1 + (f / high) ** 6) * (f / 1000) ** tilt
    out = np.fft.irfft(spectrum * shape, size)[:n]
    return out / (np.abs(out).max() + 1e-9)


def _time(n: int) -> np.ndarray:
    return np.arange(n) / RATE


def _sine(freq: np.ndarray | float, n: int) -> np.ndarray:
    return np.sin(2 * np.pi * np.cumsum(np.broadcast_to(freq, n)) / RATE)


def _edges(x: np.ndarray, start: float = 0.01, end: float = 0.05) -> np.ndarray:
    a, b = min(int(start * RATE), len(x)), min(int(end * RATE), len(x))
    x = x.copy()
    x[:a] *= np.linspace(0, 1, a) ** 2
    x[len(x) - b:] *= np.linspace(1, 0, b) ** 2
    return x


def _hits(n: int, rng: np.random.Generator, count: int, low: float, high: float, decay: float, crowd: float = 1.0) -> np.ndarray:
    """Many short knocks: stones, coins, rain on a roof. crowd above 1 puts most of them near the start."""
    out = np.zeros(n)
    for _ in range(count):
        at, long = int(n * rng.random() ** crowd), int(decay * 6 * RATE)
        t = _time(min(long, n - at))
        if not len(t):
            continue
        ring = sum(np.sin(2 * np.pi * rng.uniform(low, high) * t + rng.uniform(0, 6)) for _ in range(3)) / 3
        out[at:at + len(t)] += rng.uniform(0.25, 1) * np.exp(-t / decay) * ring
    return out / (np.abs(out).max() + 1e-9)


def whoosh(n, rng):
    p = np.linspace(0, 1, n)
    return (_noise(n, rng, 200, 1100) * np.sin(np.pi * p) ** 2 + 0.6 * _noise(n, rng, 900, 5000) * np.sin(np.pi * p ** 0.7) ** 6) / 1.4


def thud(n, rng):
    t = _time(n)
    return _edges(_sine(42 + 75 * np.exp(-t * 22), n) * np.exp(-t * 7) + 0.35 * _noise(n, rng, 60, 900) * np.exp(-t * 26), 0.002)


def stones(n, rng):
    return 0.75 * _hits(n, rng, int(n / RATE * 60) + 8, 900, 3800, 0.012, 1.6) + 0.3 * _noise(n, rng, 500, 3000) * np.exp(-_time(n) * 5)


def ding(n, rng):
    t = _time(n)
    return _edges(sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1318.5, 1, 5), (2637, 0.35, 8), (3951, 0.15, 12))) / 1.5, 0.002)


def tick(n, rng):
    t = _time(n)
    return np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 160)


def count(n, rng):
    """The small ticks under a number that counts up, then a ding."""
    out, at = np.zeros(n), 0.0
    for k in range(14):
        i, one = int(at * RATE), tick(int(0.05 * RATE), rng) * 0.5
        out[i:i + len(one)] += one[:max(0, n - i)]
        at += 0.035 + 0.004 * k
    i = min(int(at * RATE), n)
    out[i:] += 0.7 * ding(n - i, rng) if n > i else 0
    return out


def rain(n, rng):
    return _edges(0.55 * _noise(n, rng, 700, 9000, -0.35) + 0.4 * _hits(n, rng, int(n / RATE * 90), 1500, 5200, 0.004), 0.4, 0.4)


def thunder(n, rng):
    t = _time(n)
    return _edges(_noise(n, rng, 25, 170, -0.6) * np.exp(-t * 1.3) * (0.6 + 0.4 * np.abs(_noise(n, rng, 0.5, 5))), 0.05, 0.5)


def water(n, rng):
    t, out = _time(n), 0.35 * _noise(n, rng, 350, 2200)
    for _ in range(int(n / RATE * 16)):
        at = int(rng.random() * n)
        s = t[:min(int(0.08 * RATE), n - at)]
        if len(s):
            out[at:at + len(s)] += 0.5 * _sine(rng.uniform(450, 1100) * (1 + 6 * s), len(s)) * np.exp(-s * 45)
    return _edges(out / (np.abs(out).max() + 1e-9), 0.25, 0.3)


def wind(n, rng):
    return _edges(_noise(n, rng, 90, 700, -0.5) * (0.55 + 0.45 * _noise(n, rng, 0.05, 0.6)), 0.5, 0.5)


def train(n, rng):
    """Wheels over the joints of the rails, four knocks for each coach, on top of a low roll."""
    t, out = _time(n), 0.5 * _noise(n, rng, 35, 260, -0.4)
    out += 0.16 * _noise(n, rng, 1200, 5200)
    knock, at = np.zeros(n), 0.05
    while at < n / RATE:
        for d in (0.0, 0.13, 0.42, 0.55):
            i = int((at + d) * RATE)
            s = t[:max(0, min(int(0.16 * RATE), n - i))]
            if len(s):
                knock[i:i + len(s)] += (_sine(95 + 60 * np.exp(-s * 60), len(s)) * np.exp(-s * 30) + 0.4 * np.sin(2 * np.pi * 1850 * s) * np.exp(-s * 70)) * rng.uniform(0.8, 1)
        at += 1.12
    return _edges(out + 0.8 * knock, 0.3, 0.3) / 1.5


def horn(n, rng):
    t, out = _time(n), np.zeros(n)
    for f in (311, 370, 466):
        out += sum(np.sin(2 * np.pi * f * k * t * (1 + 0.0007 * np.sin(2 * np.pi * 5 * t))) / k ** 1.25 for k in range(1, 9))
    return _edges(out / np.abs(out).max(), 0.08, 0.25)


def metal(n, rng):
    t = _time(n)
    return _edges(sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((523, 1, 4), (1411, 0.7, 6), (2290, 0.5, 8), (3760, 0.3, 11))) / 2, 0.002)


def machine(n, rng):
    t = _time(n)
    return _edges(0.5 * _noise(n, rng, 60, 420) * (0.6 + 0.4 * np.sin(2 * np.pi * 9 * t)) + 0.35 * np.sin(2 * np.pi * 72 * t) + 0.12 * np.sin(2 * np.pi * 288 * t), 0.2, 0.2)


def electric(n, rng):
    t = _time(n)
    hum = 0.5 * np.tanh(3 * np.sin(2 * np.pi * 100 * t)) * (0.6 + 0.4 * np.abs(_noise(n, rng, 2, 30)))
    crackle = 0.35 * _noise(n, rng, 2500, 9000) * (rng.random(n // 480 + 1).repeat(480)[:n] > 0.7)
    return _edges(hum + crackle, 0.02, 0.08)


def fire(n, rng):
    return _edges(0.5 * _noise(n, rng, 60, 700, -0.4) + 0.45 * _hits(n, rng, int(n / RATE * 26), 1200, 5000, 0.003), 0.3, 0.3)


def boom(n, rng):
    t = _time(n)
    return _edges(_sine(34 + 60 * np.exp(-t * 9), n) * np.exp(-t * 2.6) + 0.5 * _noise(n, rng, 40, 1600, -0.5) * np.exp(-t * 5), 0.002, 0.2)


def rise(n, rng):
    p = np.linspace(0, 1, n)
    return _edges((0.5 * _sine(160 * 2 ** (2.2 * p), n) + 0.7 * _noise(n, rng, 500, 6000)) * p ** 2.2, 0.01, 0.03)


def hum(n, rng):
    """A soft glow: force, heat, light or current that flows."""
    t = _time(n)
    return _edges(sum(np.sin(2 * np.pi * f * t + k) for k, f in enumerate((110, 164.8, 220, 277.2))) / 4 * (0.65 + 0.35 * np.sin(2 * np.pi * 2.2 * t)), 0.4, 0.4)


def crumble(n, rng):
    t = _time(n)
    return _edges(0.6 * _noise(n, rng, 40, 420, -0.4) * (0.7 + 0.3 * _noise(n, rng, 2, 12)) + 0.5 * _hits(n, rng, int(n / RATE * 45), 250, 1500, 0.02) * np.minimum(1, t * 4), 0.1, 0.25)


SOUNDS = {f.__name__: f for f in (whoosh, thud, stones, ding, tick, count, rain, thunder, water, wind, train, horn, metal, machine, electric, fire, boom, rise, hum, crumble)}
# How loud each one sits under the voice, before the level the scene asks for.
LEVELS = {"whoosh": 0.22, "thud": 0.5, "stones": 0.26, "ding": 0.14, "tick": 0.1, "count": 0.16, "rain": 0.12, "thunder": 0.4, "water": 0.14, "wind": 0.12, "train": 0.24, "horn": 0.1,
          "metal": 0.14, "machine": 0.16, "electric": 0.1, "fire": 0.18, "boom": 0.55, "rise": 0.14, "hum": 0.1, "crumble": 0.28}
SECONDS = {"whoosh": 0.55, "thud": 0.7, "stones": 0.8, "ding": 0.9, "tick": 0.05, "count": 1.6, "thunder": 2.6, "horn": 0.9, "metal": 0.9, "boom": 1.8, "rise": 0.9, "crumble": 1.4}


def make(name: str, seconds: float = 0, seed: int = 0) -> np.ndarray:
    seconds = seconds or SECONDS.get(name, 2.0)
    return SOUNDS[name](max(1, int(seconds * RATE)), np.random.default_rng(seed)) * LEVELS[name]


# --- music ---
_A = 220.0
MOODS = {  # chords as half steps from A, beats a minute, how bright the notes are
    "curious": ([(0, 3, 7), (-4, 0, 3), (3, 7, 10), (-2, 2, 5)], 104, 0.5),
    "tense": ([(0, 3, 7), (0, 3, 8), (-2, 3, 7), (-1, 2, 7)], 92, 0.35),
    "wonder": ([(0, 4, 7), (-3, 0, 4), (5, 9, 12), (7, 11, 14)], 96, 0.6),
}


def _pluck(freq: float, seconds: float, bright: float) -> np.ndarray:
    t = _time(int(seconds * RATE))
    return _edges(sum(a * np.sin(2 * np.pi * freq * k * t) * np.exp(-t * d) for k, a, d in ((1, 1, 5), (4, 0.35 * bright, 16), (9.2, 0.12 * bright, 40))), 0.003)


def music(seconds: float, mood: str = "curious", seed: int = 0) -> np.ndarray:
    """A light pattern of plucks, bass and shaker that stays out of the way of the voice. Two channels."""
    chords, bpm, bright = MOODS.get(mood, MOODS["curious"])
    rng, n, step = np.random.default_rng(seed), int(seconds * RATE), 60 / bpm / 2
    left, right, k = np.zeros(n + RATE * 3), np.zeros(n + RATE * 3), 0
    order = [0, 2, 1, 2, 3, 2, 1, 2] if rng.random() < 0.5 else [0, 1, 2, 3, 2, 1, 2, 1]
    while k * step < seconds:
        at, chord, bar = int(k * step * RATE), chords[(k // 8) % len(chords)], k // 8
        notes = [*chord, chord[0] + 12]
        if k % 8 == 0 or k % 8 == 5:
            t = _time(int(0.5 * RATE))
            low = 0.55 * np.sin(2 * np.pi * _A / 4 * 2 ** (chord[0] / 12) * t + 0.4 * np.sin(2 * np.pi * _A / 2 * 2 ** (chord[0] / 12) * t)) * np.exp(-t * 5)
            low = _edges(low, 0.005)
            left[at:at + len(low)] += low
            right[at:at + len(low)] += low
        if bar >= 1 or k % 2 == 0:
            one, side = _pluck(_A * 2 ** (notes[order[k % 8]] / 12 + 1), 0.9, bright) * (0.32 if k % 2 else 0.42), 0.35 + 0.3 * (k % 3) / 2
            left[at:at + len(one)] += one * (1 - side)
            right[at:at + len(one)] += one * side
        if bar >= 2:
            shake = _noise(int(0.06 * RATE), rng, 5000, 12000) * np.exp(-_time(int(0.06 * RATE)) * 60) * (0.1 if k % 2 else 0.05)
            left[at:at + len(shake)] += shake * 0.8
            right[at:at + len(shake)] += shake
        k += 1
    pad = np.zeros(n + RATE * 3)
    bar = step * 8
    for b in range(int(seconds / bar) + 1):
        m, at = int((bar + 0.6) * RATE), int(b * bar * RATE)
        t = _time(m)
        tone = sum(np.sin(2 * np.pi * _A * 2 ** (h / 12) * t + h) + 0.5 * np.sin(2 * np.pi * _A * 1.003 * 2 ** (h / 12) * t) for h in chords[b % len(chords)])
        pad[at:at + m] += _edges(tone * 0.05, 0.5, 0.6)[:len(pad) - at]
    out = np.stack([left + pad, right + pad])[:, :n]
    # A short echo gives the plucks a room.
    for delay, gain in ((0.19, 0.22), (0.31, 0.14)):
        d = int(delay * RATE)
        out[:, d:] += gain * out[::-1, :-d]
    out[:, :int(0.3 * RATE)] *= np.linspace(0, 1, int(0.3 * RATE))
    tail = min(n, int(1.2 * RATE))
    out[:, n - tail:] *= np.linspace(1, 0, tail) ** 1.5
    return out / (np.abs(out).max() + 1e-9)
