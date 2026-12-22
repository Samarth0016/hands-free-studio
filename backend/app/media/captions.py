"""ASS subtitles: word-by-word captions, nameplate, title bar, progress bar and the closing quote."""
import re
from dataclasses import dataclass

from ..schemas import PartSpec
from . import fonts

W, H = 1080, 1920
SAFE_LEFT, SAFE_RIGHT = 60, W - 150
CENTER = (SAFE_LEFT + SAFE_RIGHT) // 2
SAFE_WIDTH = SAFE_RIGHT - SAFE_LEFT
SAFE_TOP, SAFE_BOTTOM = 220, H - 420

CAPTION_PX = 74
LINE_STEP = 98
CAPTION_TOP = SAFE_BOTTOM - 2 * LINE_STEP - 12
MAX_WORDS = 7
TITLE_PX, LABEL_PX, NAME_PX = 36, 28, 38
BAR_TOP, BAR_HEIGHT = 306, 6

WHITE, YELLOW, GOLD, INK = "#FFFFFF", "#FFDD2D", "#F2B84B", "#0B0D14"
_SENTENCE_END = re.compile(r"[.?!।…][\"'”’)]*$")
NARRATOR_COLOR = "#DCE3EE"
SPEAKER_COLORS = ["#5EE0D0", "#FF8A73", "#C3A2FF", "#7DBBFF", "#FF9CCB", "#8FE388", "#FFB861", "#B8C4FF"]


def color(hex_rgb: str) -> str:
    return f"&H{hex_rgb[5:7]}{hex_rgb[3:5]}{hex_rgb[1:3]}&"


def escape(text: str) -> str:
    """Make text literal. ASS has no escape for a backslash, so an invisible joiner after it breaks the sequence."""
    text = " ".join(text.split())
    return text.replace("\\", "\\\u2060").replace("{", "\\{").replace("}", "\\}")


def timestamp(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def _event(start: float, end: float, text: str, layer: int = 5) -> str:
    return f"Dialogue: {layer},{timestamp(start)},{timestamp(end)},Base,,0,0,0,,{text}"


def _style(size: int, fill: str, x: float, y: float, align: int, outline: float = 0, shadow: float = 0) -> str:
    return (
        f"\\an{align}\\pos({x:.0f},{y:.0f})\\fs{fonts.ass_size(size)}\\1c{color(fill)}\\3c{color(INK)}\\4c{color(INK)}"
        f"\\bord{outline}\\shad{shadow}"
    )


def _pill(x: float, y: float, width: float, height: float) -> str:
    """Rounded rectangle path, top left at x, y."""
    r, k = height / 2, height / 2 * 0.45
    points = [
        f"m {x + r:.0f} {y:.0f} l {x + width - r:.0f} {y:.0f}",
        f"b {x + width - k:.0f} {y:.0f} {x + width:.0f} {y + k:.0f} {x + width:.0f} {y + r:.0f}",
        f"b {x + width:.0f} {y + height - k:.0f} {x + width - k:.0f} {y + height:.0f} {x + width - r:.0f} {y + height:.0f}",
        f"l {x + r:.0f} {y + height:.0f}",
        f"b {x + k:.0f} {y + height:.0f} {x:.0f} {y + height - k:.0f} {x:.0f} {y + r:.0f}",
        f"b {x:.0f} {y + k:.0f} {x + k:.0f} {y:.0f} {x + r:.0f} {y:.0f}",
    ]
    return " ".join(points)


def _shape(path: str, fill: str, alpha: int = 0, tags: str = "") -> str:
    return f"{{\\an7\\pos(0,0)\\bord0\\shad0\\1c{color(fill)}\\1a&H{alpha:02X}&{tags}\\p1}}{path}"


def _rect(x: float, y: float, width: float, height: float) -> str:
    return f"m {x:.0f} {y:.0f} l {x + width:.0f} {y:.0f} {x + width:.0f} {y + height:.0f} {x:.0f} {y + height:.0f}"


def speaker_color(part: PartSpec, speaker: str) -> str:
    keys = [c.key.lower() for c in part.characters]
    key = speaker.lower()
    return SPEAKER_COLORS[keys.index(key) % len(SPEAKER_COLORS)] if key in keys else NARRATOR_COLOR


# --- layout ---
def wrap(words: list[str], size: int, max_width: float) -> list[list[str]]:
    rows: list[list[str]] = []
    for word in words:
        if rows and fonts.width(" ".join([*rows[-1], word]), size) <= max_width:
            rows[-1].append(word)
        else:
            rows.append([word])
    return rows


def balanced(words: list[str], size: int, max_width: float) -> list[list[str]]:
    """Wrap to the fewest rows, then narrow them while the count holds, so no word is left alone on the last row."""
    rows = wrap(words, size, max_width)
    width = max_width
    while width > max_width * 0.4:
        width -= max_width * 0.03
        narrower = wrap(words, size, width)
        if len(narrower) > len(rows) or any(fonts.width(" ".join(row), size) > width for row in narrower):
            break
        rows = narrower
    return rows


def _sentences(words: list[str]) -> list[list[str]]:
    groups: list[list[str]] = [[]]
    for word in words:
        if len(groups[-1]) >= 3 and _SENTENCE_END.search(groups[-1][-1]):
            groups.append([])
        groups[-1].append(word)
    if len(groups) > 1 and len(groups[-1]) < 2:
        groups[-2:] = [groups[-2] + groups[-1]]
    return groups


def chunk_words(words: list[str]) -> list[list[list[str]]]:
    """Cards of at most two rows. Each sentence is shared out evenly over as few cards as it needs."""
    cards = []
    for sentence in _sentences(words):
        for count in range(-(-len(sentence) // MAX_WORDS), len(sentence) + 1):
            edges = [round(i * len(sentence) / count) for i in range(count + 1)] if count else [0]
            rows = [balanced(sentence[a:b], CAPTION_PX, SAFE_WIDTH) for a, b in zip(edges, edges[1:])]
            if all(len(r) <= 2 for r in rows):
                break
        cards += rows
    return cards


def word_times(words: list[str], start: float, end: float) -> list[tuple[float, float]]:
    """Piper gives no word timing, so spread the line by syllables, with a rest at punctuation."""
    weights = []
    for word in words:
        syllables = len(re.findall(r"[aeiouy]+|[\u0904-\u0939](?!\u094d)", word.lower()))
        rest = 1.0 if _SENTENCE_END.search(word) else 0.5 if re.search(r"[,;:–—-]$", word) else 0
        weights.append(max(1, syllables) + 0.35 + rest)
    if weights:
        weights[-1] = max(1.0, weights[-1] - 1.0)  # the audio is trimmed after the last word
    scale = (end - start) / max(sum(weights), 0.01)
    times, cursor = [], start
    for weight in weights:
        times.append((cursor, cursor + weight * scale))
        cursor += weight * scale
    return times


# --- events ---
@dataclass(frozen=True)
class ShotClock:
    """Times inside one shot, in seconds from its first frame."""

    speech_start: float
    speech_end: float
    captions_end: float
    length: float
    offset: float  # where the shot starts in the video
    total: float  # length of the whole video
    card_start: float | None = None


def _caption_events(display: str, clock: ShotClock) -> list[str]:
    words = display.split()
    times = word_times(words, clock.speech_start, clock.speech_end)
    events, index = [], 0
    cards = chunk_words(words)
    for number, rows in enumerate(cards):
        count = sum(map(len, rows))
        last_card = number == len(cards) - 1
        for active in range(count):
            begins = times[index + active][0]
            if number == 0 and active == 0:
                begins = max(0.0, clock.speech_start - 0.05)
            last = active == count - 1
            ends = clock.captions_end if last and last_card else times[index + active][1]
            position, lines = 0, []
            for row in rows:
                parts = []
                for word in row:
                    fill = YELLOW if position == active else WHITE
                    parts.append(f"{{\\1c{color(fill)}}}{escape(word)}")
                    position += 1
                lines.append(" ".join(parts))
            widest = max(fonts.width(" ".join(row), CAPTION_PX) for row in rows)
            fit = f"\\fscx{100 * SAFE_WIDTH / widest:.0f}" if widest > SAFE_WIDTH else ""
            pop = "\\fscy90\\t(0,90,\\fscy100)" if active == 0 else ""
            y = CAPTION_TOP + (0 if len(rows) == 2 else LINE_STEP / 2)
            for row_number, line in enumerate(lines):
                style = _style(CAPTION_PX, WHITE, CENTER, y + row_number * LINE_STEP, 8, 5.5, 2.5)
                events.append(_event(begins, ends, f"{{{style}{fit}{pop}}}{line}"))
        index += count
    return events


def _nameplate(part: PartSpec, speaker: str, clock: ShotClock) -> list[str]:
    name = " ".join(speaker.replace("_", " ").split()).upper() or "NARRATOR"
    fill = speaker_color(part, speaker)
    height = 58
    width = min(SAFE_WIDTH, fonts.width(name, NAME_PX) + 52)
    top = CAPTION_TOP - height - 18
    fade = "\\fad(110,0)"
    return [
        _event(0, clock.captions_end, _shape(_pill(CENTER - width / 2, top, width, height), fill, 0x10, fade), 4),
        _event(0, clock.captions_end, f"{{{_style(NAME_PX, INK, CENTER, top + height / 2, 5)}{fade}}}{escape(name)}", 5),
    ]


def _fit(text: str, size: int, max_width: float) -> str:
    text = " ".join(text.split())
    if fonts.width(text, size) <= max_width:
        return text
    while text and fonts.width(text + "…", size) > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def _title_bar(part: PartSpec, clock: ShotClock) -> list[str]:
    label = part.part_label.upper()
    label_width = fonts.width(label, LABEL_PX) + 40
    title = _fit(part.series_title, TITLE_PX, SAFE_WIDTH - label_width - 24)
    middle = 268
    end = clock.length + 0.1
    left, right = SAFE_LEFT, SAFE_RIGHT
    x0 = left + (right - left) * clock.offset / clock.total
    x1 = left + (right - left) * min(1.0, (clock.offset + clock.length) / clock.total)
    clip = f"\\clip({left},{BAR_TOP},{x0:.0f},{BAR_TOP + BAR_HEIGHT})"
    clip += f"\\t(0,{clock.length * 1000:.0f},\\clip({left},{BAR_TOP},{x1:.0f},{BAR_TOP + BAR_HEIGHT}))"
    track = _pill(left, BAR_TOP, right - left, BAR_HEIGHT)
    return [
        _event(0, end, f"{{{_style(TITLE_PX, WHITE, left, middle, 4, 2, 1)}}}{escape(title)}", 2),
        _event(0, end, _shape(_pill(right - label_width, middle - 23, label_width, 46), GOLD, 0x08), 2),
        _event(0, end, f"{{{_style(LABEL_PX, INK, right - label_width / 2, middle, 5)}}}{escape(label)}", 3),
        _event(0, end, _shape(track, WHITE, 0xB4), 2),
        _event(0, end, _shape(track, GOLD, 0, clip), 3),
    ]


def _quote_card(part: PartSpec, clock: ShotClock) -> list[str]:
    start = clock.card_start
    text = " ".join(part.moral_line.split()).strip("\"'“”")
    if start is None or not text:
        return []
    end = clock.length + 0.1
    width = SAFE_WIDTH - 60
    size = next((s for s in (76, 68, 60, 52) if len(wrap(text.split(), s, width)) <= 4), 44)
    rows = balanced(text.split(), size, width)
    step = round(size * 1.36)
    top = 880 - len(rows) * step / 2
    events = [
        _event(start, end, _shape(_rect(0, 0, W, H), "#05060C", 0x58, "\\fad(350,0)"), 1),
        _event(start, end, f"{{{_style(170, GOLD, CENTER, top - 120, 5)}\\fad(350,0)}}“", 6),
        _event(start + 0.25, end, _shape(_pill(CENTER - 70, top + len(rows) * step + 44, 140, 6), GOLD, 0, "\\fad(350,0)"), 6),
    ]
    for number, row in enumerate(rows):
        begin = start + 0.1 + 0.12 * number
        style = _style(size, WHITE, CENTER, top + number * step, 8, 3, 2)
        events.append(_event(begin, end, f"{{{style}\\fad(300,0)}}{escape(' '.join(row))}", 6))
    return events


def shot_subtitles(part: PartSpec, index: int, clock: ShotClock) -> str:
    line = part.dialogue[index]
    events = [
        *_title_bar(part, clock), *_nameplate(part, line.speaker, clock),
        *_caption_events(line.display or line.line, clock), *_quote_card(part, clock),
    ]
    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Base,{fonts.FAMILY},80,&H00FFFFFF,&H00FFFFFF,&H00140D0B,&H80140D0B,-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text", *events, "",
    ])
