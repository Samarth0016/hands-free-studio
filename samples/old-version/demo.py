"""Offline stand-ins: illustrated night scenes and a vowel-like hum. Nothing here is used in a real run."""
import math
import random
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..schemas import PartSpec
from . import files, fonts

SIZE = (768, 1344)
W, H = SIZE
HORIZON = 900
# sky top, sky at the horizon, far hills, near ground
PALETTES = [
    ((12, 16, 44), (190, 104, 58), (38, 36, 66), (14, 14, 28)),
    ((8, 20, 42), (72, 104, 138), (24, 42, 66), (9, 15, 27)),
    ((24, 12, 44), (176, 82, 92), (50, 30, 66), (17, 11, 28)),
    ((10, 26, 40), (208, 148, 70), (34, 48, 62), (13, 19, 25)),
]
COATS = [(196, 92, 60), (72, 140, 150), (150, 100, 176), (190, 150, 70)]


def _gradient(top: tuple[int, ...], bottom: tuple[int, ...], height: int, power: float = 1.6) -> Image.Image:
    ramp = np.linspace(0, 1, height)[:, None, None] ** power
    colors = np.array(top) * (1 - ramp) + np.array(bottom) * ramp
    return Image.fromarray(np.broadcast_to(colors, (height, W, 3)).astype(np.uint8))


def _glow(image: Image.Image, center: tuple[float, float], radius: float, color: tuple[int, int, int], strength: float) -> Image.Image:
    y, x = np.mgrid[0:H, 0:W]
    falloff = np.exp(-(((x - center[0]) ** 2 + (y - center[1]) ** 2) / (2 * radius**2)))[..., None] * strength
    base = np.asarray(image, np.float32)
    return Image.fromarray((base + (255 - base) * falloff * np.array(color) / 255).clip(0, 255).astype(np.uint8))


def _hills(draw: ImageDraw.ImageDraw, rng: random.Random, base: int, height: int, color: tuple[int, ...]) -> None:
    phases = [(rng.uniform(0, 6.3), rng.uniform(0.004, 0.012)) for _ in range(3)]
    ridge = [(x, base - height * (0.5 + sum(math.sin(x * f + p) for p, f in phases) / 6)) for x in range(0, W + 8, 8)]
    draw.polygon([(0, H), *ridge, (W, H)], fill=color)


def _house(draw: ImageDraw.ImageDraw, rng: random.Random, x: int, ground: int, color: tuple[int, ...]) -> None:
    width, height = rng.randint(170, 230), rng.randint(150, 220)
    draw.rectangle([x, ground - height, x + width, ground + 20], fill=color)
    draw.polygon([(x - 24, ground - height), (x + width / 2, ground - height - 90), (x + width + 24, ground - height)], fill=color)
    for column in range(2):
        left = x + 32 + column * (width - 104)
        lit = rng.random() < 0.75
        draw.rectangle([left, ground - height + 44, left + 40, ground - height + 100], fill=(255, 196, 104) if lit else (30, 34, 52))
        draw.line([left + 20, ground - height + 44, left + 20, ground - height + 100], fill=color, width=4)


def _person(image: Image.Image, x: float, feet: float, height: float, coat: tuple[int, int, int], light: float, long_hair: bool) -> Image.Image:
    """A silhouette with a rim of colour on the side that faces the light."""
    shape = Image.new("L", SIZE, 0)
    draw = ImageDraw.Draw(shape)
    u = height / 100
    top = feet - height

    def body(points: list[tuple[float, float]]) -> None:
        draw.polygon([(x + side * dx * u, top + dy * u) for side, half in ((1, points), (-1, points[::-1])) for dx, dy in half], fill=255)

    draw.ellipse([x - 6 * u, top, x + 6 * u, top + 15 * u], fill=255)
    if long_hair:
        body([(3, 0), (7, 4), (8, 14), (9, 27), (4, 30)])
        body([(2.6, 12), (3, 17), (10, 20), (14, 27), (15, 45), (11, 52), (13, 70), (17, 96), (0, 97)])
    else:
        body([(1.5, -1.5), (5, 0), (7, 4), (6.4, 8), (0, 9)])
        body([(2.8, 12), (3, 17), (11, 19.5), (14, 25), (15, 42), (14.5, 55), (11.5, 56), (12.5, 63), (0, 64)])
        for side in (-1, 1):
            draw.polygon([(x + side * a * u, top + b * u) for a, b in ((0.6, 60), (11, 60), (8.6, 97), (11, 100), (3, 100))], fill=255)
    # Blur and threshold rounds off the polygon corners.
    shape = shape.filter(ImageFilter.GaussianBlur(1.5 * u)).point(lambda v: max(0, min(255, (v - 118) * 12)))
    shift = int(6 if light > x else -6)
    dark = tuple(int(c * 0.2 + 8) for c in coat)
    image.paste(tuple(min(255, int(c * 1.15 + 20)) for c in coat), (0, 0), shape)
    inner = Image.new("L", SIZE, 0)
    inner.paste(shape, (-shift, 3))
    inner = inner.filter(ImageFilter.GaussianBlur(2))
    image.paste(dark, (0, 0), Image.fromarray(np.minimum(np.asarray(shape), np.asarray(inner))))
    return image


def draw_scene(part: PartSpec, index: int, target: Path) -> None:
    shot, line = part.shots[index], part.dialogue[index]
    seed = int(files.key_of(part.series_id, part.part_number, index)[:8], 16)
    rng = random.Random(seed)
    top, low, far, near = PALETTES[(index + part.part_number) % len(PALETTES)]

    image = Image.new("RGB", SIZE, near)
    image.paste(_gradient(top, low, HORIZON), (0, 0))
    draw = ImageDraw.Draw(image)
    for _ in range(110):
        x, y, r = rng.uniform(0, W), rng.uniform(0, HORIZON * 0.6), rng.uniform(0.6, 2.2)
        shade = rng.randint(130, 235)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(shade, shade, min(255, shade + 16)))

    moon = (rng.uniform(170, W - 360), rng.uniform(370, 440))
    image = _glow(image, moon, 150, (255, 226, 170), 0.55)
    draw = ImageDraw.Draw(image)
    draw.ellipse([moon[0] - 62, moon[1] - 62, moon[0] + 62, moon[1] + 62], fill=(255, 238, 204))
    for dx, dy, r in ((-20, -14, 13), (18, 10, 18), (-6, 28, 9)):
        draw.ellipse([moon[0] + dx - r, moon[1] + dy - r, moon[0] + dx + r, moon[1] + dy + r], fill=(243, 220, 180))
    _hills(draw, rng, HORIZON, 230, far)
    middle = tuple((a + b) // 2 for a, b in zip(far, near, strict=True))
    _hills(draw, rng, HORIZON + 60, 120, middle)
    for x in rng.sample([-30, 170, 380, 580], 2):
        _house(draw, rng, x, HORIZON + 70, tuple(int(c * 0.9) for c in middle))
    draw.rectangle([0, HORIZON + 80, W, H], fill=near)
    draw.polygon([(W * 0.40, HORIZON + 80), (W * 0.60, HORIZON + 80), (W * 1.05, H), (-W * 0.05, H)], fill=tuple(c + 12 for c in near))

    lamp = 128 if moon[0] > W * 0.4 else W - 128
    draw = ImageDraw.Draw(image)
    draw.line([lamp, 560, lamp, 1130], fill=(12, 12, 20), width=11)
    draw.rounded_rectangle([lamp - 24, 520, lamp + 24, 576], 8, fill=(255, 214, 130), outline=(12, 12, 20), width=6)
    image = _glow(image, (lamp, 548), 120, (255, 190, 96), 0.75)
    image = _glow(image, (lamp, 1130), 210, (255, 170, 80), 0.3)

    haze = Image.new("RGB", SIZE, low)
    ramp = np.zeros((H, W), np.float32)
    ramp[HORIZON - 160: HORIZON + 160] = (np.hanning(320) * 70)[:, None]
    image.paste(haze, (0, 0), Image.fromarray(ramp.astype(np.uint8)))

    keys = [c.key.lower() for c in part.characters]
    cast = [key for key in dict.fromkeys(k.lower() for k in shot.ref_chars) if key in keys][:3]
    spots = {1: [0.5], 2: [0.34, 0.66], 3: [0.24, 0.5, 0.76]}.get(len(cast), [])
    close_up = 820 if len(cast) == 1 and shot.camera_mood in ("punch_in", "dolly_in", "shake_impact") else 610
    for key, spot in zip(cast, spots, strict=True):
        speaking = key == line.speaker.lower()
        height = close_up * (1.06 if speaking else 0.94)
        image = _person(image, W * spot, 1150 + (height - 610) * 0.5, height, COATS[keys.index(key) % len(COATS)], lamp, keys.index(key) % 2 == 1)

    rain = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    streaks = ImageDraw.Draw(rain)
    for _ in range(150):
        x, y, size = rng.uniform(-20, W), rng.uniform(0, H), rng.uniform(14, 40)
        streaks.line([x, y, x - size * 0.16, y + size], fill=(200, 214, 240, rng.randint(24, 70)), width=2)
    image.paste(rain, (0, 0), rain)

    draw = ImageDraw.Draw(image, "RGBA")
    font = fonts.bold(30)
    draw.rounded_rectangle([W - 282, 345, W - 142, 395], 25, fill=(0, 0, 0, 120), outline=(255, 206, 120, 200), width=2)
    draw.text((W - 212, 370), "DEMO", font=font, fill=(255, 214, 140, 235), anchor="mm")
    image.save(target, quality=93)


FORMANTS = [(730, 1090, 2440), (530, 1840, 2480), (390, 1990, 2550), (570, 840, 2410), (440, 1020, 2240)]


def hum(text: str, pitch: float, pace: float, rate: int) -> np.ndarray:
    rng = np.random.default_rng(int(files.key_of(text)[:8], 16))
    pitches, envelopes, vowels = [], [], []
    for word in re.findall(r"\w+", text) or ["hm"]:
        for _ in range(max(1, len(re.findall(r"[aeiouy]+", word.lower())))):
            count = int(rate * pace * rng.uniform(0.13, 0.19))
            pitches.append(np.full(count, pitch * rng.uniform(0.92, 1.1)))
            envelopes.append(np.sin(np.pi * np.linspace(0.08, 0.92, count)) ** 0.7 * rng.uniform(0.75, 1))
            vowels.append(np.full(count, rng.integers(len(FORMANTS))))
        pause = int(rate * 0.035)
        pitches.append(np.full(pause, pitch))
        envelopes.append(np.zeros(pause))
        vowels.append(np.full(pause, vowels[-1][0]))

    window = np.hanning(int(rate * 0.05))
    window /= window.sum()
    smooth = lambda values: np.convolve(np.pad(values, len(window) // 2, "edge"), window, "same")[len(window) // 2:][: len(values)]  # noqa: E731
    frequency = smooth(np.concatenate(pitches))
    frequency *= np.linspace(1.05, 0.92, len(frequency))
    vowel = np.concatenate(vowels).astype(int)
    formants = [smooth(np.array(FORMANTS, float)[vowel, i]) for i in range(3)]
    phase = 2 * np.pi * np.cumsum(frequency) / rate
    out = np.zeros(len(phase))
    for harmonic in range(1, int(3200 / pitch)):
        tone = harmonic * frequency
        gain = sum(level * np.exp(-(((tone - f) / width) ** 2)) for f, width, level in zip(formants, (130, 170, 240), (1, 0.45, 0.16), strict=True))
        out += np.sin(harmonic * phase) * (gain + 0.12 / harmonic)
    out *= smooth(np.concatenate(envelopes))
    return (0.5 * out / np.abs(out).max()).astype(np.float32)
