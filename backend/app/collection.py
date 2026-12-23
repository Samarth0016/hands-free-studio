"""The studio's collection of 3D things, so that a reel can be about almost anything.

Before the director builds a scene, this looks for real models of what the pictures show: first in the starter set and among the things of
earlier reels, then in the free library Objaverse. What a reel has used stays, and so does what the director has built itself, so the
collection grows by itself.
"""
import contextlib
import hashlib
import io
import json
import logging
import math
import re
import shutil
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

from . import example, stock
from .config import Settings
from .db import DB, now_iso
from .media import models, stage
from .schemas import Script, Thing

log = logging.getLogger(__name__)
MOST = 12  # different things that are looked for in one reel
EACH = 3  # models of one thing to choose from
KNOWN = 2  # of them from the starter set or an earlier reel, and then only one new one
PATIENCE = 150  # seconds for all the downloads of a reel
VIEW = 256  # pixels of one view on a sheet
HEAVY = 300_000  # triangles


def folder(settings: Settings) -> Path:
    return settings.root / "things"


def owned(db: DB) -> list[Thing]:
    return [Thing(**json.loads(r["spec"])) for r in db.all("SELECT spec FROM things ORDER BY used_at DESC")]


def wanted(script: Script) -> list[str]:
    """What the pictures need, the main thing of every beat first."""
    lists = [[" ".join(re.findall(r"[a-z0-9]+|/", t.lower())) for t in beat.things] for beat in script.beats]
    in_turn = [things[i] for i in range(max(map(len, lists))) for things in lists if i < len(things) and things[i].strip("/ ")]
    return list(dict.fromkeys(in_turn))[:MOST]


# --- before the scenes ---

def offer(db: DB, settings: Settings, words: list[str], offline: bool = False) -> list[Thing]:
    """Up to three models for each of the words, ready to be put on the stage. Offline there are only those that are on the disk."""
    earlier = owned(db)
    own = {t.id: t for t in [*stock.things(), *earlier]}
    index = models.Index([*stock.found(), *(
        models.Found(t.uid, t.folder, t.name, t.about or t.name, t.wanted, t.wanted.replace("/", ","), t.author, t.licence, len(t.clips), 3 + min(t.uses, 6) / 3, t.id) for t in earlier)])
    waiting = {w: deque(h for h in index.find(w, 4 * EACH) if not offline or (h.own and _here(own[h.own], settings))) for w in words}
    found: list[Thing] = []
    taken, until = set(), time.monotonic() + PATIENCE
    for _ in range(3):  # what turns out to be unusable is replaced by the next best
        batch = []
        for word, hits in waiting.items():
            here = [t for t in found if t.wanted == word]
            while hits and len(here) < EACH:
                hit, known = hits.popleft(), sum(t.id in own for t in here)
                if (key := hit.uid or hit.own) in taken or (known == KNOWN if hit.own else known and len(here) > known):
                    continue
                taken.add(key)
                here.append(own[hit.own].model_copy(update={"wanted": word}) if hit.own else Thing(
                    id=f"{models.slug(word.split('/')[0])}-{hit.uid[:4]}", name=hit.name, about=hit.about, wanted=word, uid=hit.uid, folder=hit.folder, author=hit.author, licence=hit.licence))
                batch.append(here[-1])
        if not batch:
            break
        found += _ready(_fetched(batch, settings, until), settings)
        if time.monotonic() > until:
            break
    return sorted(found, key=lambda t: words.index(t.wanted))


def for_demo(settings: Settings) -> list[Thing]:
    """The model of the example reel, which needs no internet."""
    folder(settings).mkdir(parents=True, exist_ok=True)
    shutil.copy(example.MODEL_FILE, _file(settings, example.MODEL))
    return _ready([example.MODEL.model_copy()], settings)


def _here(thing: Thing, settings: Settings) -> bool:
    return bool(thing.code) or _file(settings, thing).exists()


def _fetched(things: list[Thing], settings: Settings, until: float = math.inf, lanes: int = 8) -> list[Thing]:
    """Those that are on the disk now. When the library doesn't answer at all, the reason is raised."""
    missing, lost = [t for t in things if not _here(t, settings)], []
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": "shorts-swarm/1.0"}) as http, ThreadPoolExecutor(lanes) as pool:
        def one(thing: Thing) -> None:
            try:
                models.fetch(thing.uid, thing.folder, _file(settings, thing), http, until)
            except (models.Unusable, httpx.HTTPError, OSError) as error:
                log.info("The model %s can't be used: %s", thing.id, error)
                gone = isinstance(error, httpx.HTTPStatusError) and error.response.status_code < 500
                lost.extend([] if gone or isinstance(error, models.Unusable) else [error])

        list(pool.map(one, missing))
    if missing and len(lost) == len(missing):
        raise lost[0]
    return [t for t in things if _here(t, settings)]


def bring(things: list[Thing], settings: Settings) -> None:
    """Fetch what scenes use from the starter set. What can't be fetched, the stage says itself."""
    with contextlib.suppress(httpx.HTTPError, OSError):
        _fetched(things, settings)


def stock_up(settings: Settings) -> int:
    """Fetch the whole starter set, slowly, so that a reel can also be made when the library doesn't answer. Says how many are still missing."""
    for path in folder(settings).glob(".tmp-*"):  # from a download that was cut off
        path.unlink(missing_ok=True)
    everything = stock.things()
    return len(everything) - len(_fetched(everything, settings, lanes=2))


def on_disk(settings: Settings) -> set[str]:
    """What there is of the starter set without the library."""
    return {t.id for t in stock.things() if _here(t, settings)}


def _ready(things: list[Thing], settings: Settings) -> list[Thing]:
    """Those that the stage can show, with their picture and their measurements."""
    folder(settings).mkdir(parents=True, exist_ok=True)
    new = [t for t in things if not (t.size and _picture(settings, t).exists())]
    portraits = stage.portraits([on_stage(t, settings) for t in new], [on_stage(t, settings) for t in stock.things()]) if new else {}
    for thing in new:
        portrait = portraits[thing.id]
        if portrait.error or portrait.triangles > HEAVY or not portrait.image:
            log.info("The model %s can't be shown: %s", thing.id, portrait.error or "too heavy")
            things = [t for t in things if t is not thing]
            continue
        _picture(settings, thing).write_bytes(portrait.image)
        thing.size, thing.clips, thing.parts = portrait.size, portrait.clips, portrait.parts
    return things


def _file(settings: Settings, thing: Thing) -> Path:
    return folder(settings) / f"{thing.uid}.glb"


def _picture(settings: Settings, thing: Thing) -> Path:
    version = f"-{_version(thing.code)}" if thing.always and thing.code else ""  # it can look better after an update
    return folder(settings) / f"{thing.id}{version}.jpg"


def _version(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()[:4]


def on_stage(thing: Thing, settings: Settings) -> stage.Thing:
    return stage.Thing(thing.id, None if thing.code else _file(settings, thing), thing.code, thing.how, thing.always)


def complete(things: list[Thing], settings: Settings) -> bool:
    return all(_picture(settings, t).exists() and _here(t, settings) for t in things)


# --- what the director gets to see ---

def listed(things: list[Thing]) -> str:
    lines = []
    for word in dict.fromkeys(t.wanted for t in things):
        lines.append(f"\n{word}")
        lines += [f"- `{t.id}` {_told(t)}" for t in things if t.wanted == word]
    return "\n".join(lines).strip()


def _told(thing: Thing) -> str:
    size = f"width, height and length {' x '.join(f'{v:g}' for v in thing.size)}"
    if thing.always and thing.code:
        return f"from the starter set, see above. {size} m"
    told = ["from the starter set, already in its real size and facing +z" if thing.always else f"“{thing.name}”" + (f", {thing.about[:110].rstrip('. ')}" if thing.about else "")]
    told.append(size + " m" * bool(thing.code or thing.always))
    if thing.clips:
        told.append("moves: " + ", ".join(f"'{c['name']}' {c['seconds']:g} s" for c in thing.clips[:6]))
    if thing.parts:
        told.append("parts: " + ", ".join(f".{p}" for p in thing.parts))
    if thing.uses:
        told.append("built by you for an earlier reel" if thing.code else f"used before as {json.dumps(thing.how)}")
    return ". ".join(told)


def sheets(things: list[Thing], settings: Settings) -> list[bytes]:
    """Pictures of the things for the director, two rows on each sheet, each thing seen from the front and from its right side."""
    fonts = Path(__file__).parent / "stage" / "fonts"
    big, small = (ImageFont.truetype(fonts / "Poppins-SemiBold.ttf", size) for size in (30, 26))
    rows, out = [[t for t in things if t.wanted == w] for w in dict.fromkeys(t.wanted for t in things)], []
    for start in range(0, len(rows), 2):
        some, gap, high = rows[start:start + 2], 8, VIEW + 90
        sheet = Image.new("RGB", (max(map(len, some)) * (2 * VIEW + gap), len(some) * high), "#10141c")
        draw = ImageDraw.Draw(sheet)
        for y, row in enumerate(some):
            draw.text((8, y * high + 4), row[0].wanted, "#ffd21f", big)
            for x, thing in enumerate(row):
                left, top = x * (2 * VIEW + gap), y * high + 46
                with Image.open(_picture(settings, thing)) as picture:
                    sheet.paste(picture.resize((2 * VIEW, VIEW), Image.Resampling.LANCZOS), (left, top))
                draw.text((left + 8, top + VIEW + 4), thing.id, "#ffffff", small)
        file = io.BytesIO()
        sheet.save(file, "JPEG", quality=86)
        out.append(file.getvalue())
    return out


# --- after the scenes ---

def remember(db: DB, settings: Settings, used: list[Thing]) -> list[str]:
    """Keep what a reel has used. Gives the names of the things that are new. Models that were only looked at are deleted."""
    new, own = [], {r["id"] for r in db.all("SELECT id FROM things")}
    for thing in (t for t in used if not t.always):
        if thing.id not in own:
            new.append(thing.name)
        kept = thing.model_copy(update={"uses": thing.uses + 1})
        db.run("INSERT INTO things VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET spec = excluded.spec, used_at = excluded.used_at", thing.id, kept.model_dump_json(), now_iso())
    keep = {path for t in [*owned(db), *stock.things()] for path in (_file(settings, t), _picture(settings, t))}
    for path in folder(settings).glob("[!.]*"):
        if path not in keep:
            path.unlink(missing_ok=True)
    return new


def built(name: str, code: str, settings: Settings) -> Thing | None:
    """What the director has built, as a thing of the collection, if it can stand on its own."""
    thing = Thing(id=f"{name}-{_version(code)}", name=name.replace("-", " "), code=code)
    return next(iter(_ready([thing], settings)), None)


def credits(things: list[Thing]) -> str:
    """The makers of the models, as their licence asks for it."""
    taken = [t for t in things if t.uid]
    if not taken:
        return ""
    lines = [f"“{t.name}” by {t.author}, {models.LICENCES[t.licence]}, {models.PAGE.format(uid=t.uid)}" for t in taken]
    return "\n".join(["3D models, changed for this video, from Objaverse (ODC-By 1.0):", *lines, "CC BY 4.0: creativecommons.org/licenses/by/4.0"])
