"""What the studio remembers about its own videos. The agents read it before the next reel."""
import json
from pathlib import Path

from .config import Settings
from .db import DB

WATCH_NUMBERS = {"watched": "average percent watched", "shares": "shares", "followers": "new followers"}


def folder(settings: Settings, run_id: int) -> Path:
    """Where a run keeps its files."""
    return settings.root / "reels" / str(run_id)


def scene(folder: Path, beat: int) -> Path:
    """The latest test picture of a scene. It is only there while the reel is being made."""
    return folder / f"scene_{beat}.jpg"


def visibility(db: DB, settings: Settings) -> str:
    """Who can see new reels on YouTube: private, unlisted or public. The page can change what .env says."""
    return db.get("visibility") or settings.youtube_privacy


def _is_reel(spec: dict) -> bool:
    """The first weeks had stories in two parts, and scheduled uploads may be manual. Neither is an AI reel topic."""
    return not spec.get("dialogue") and not spec.get("manual")


def used_topics(db: DB) -> str:
    specs = (json.loads(r["spec"]) for r in db.all("SELECT spec FROM videos ORDER BY created_at, part_key"))
    topics = (s["topic"].strip() for s in specs if _is_reel(s))
    different = list({t.lower(): t for t in topics if t}.values())[-150:]
    return "\n".join(f"{i}. {t}" for i, t in enumerate(different, 1)) or "None yet"


def last_reels(db: DB) -> str:
    specs = (json.loads(r["spec"]) for r in db.all("SELECT spec FROM videos ORDER BY created_at DESC, part_key LIMIT 12"))
    return "\n".join([f"- {s['words']}" for s in specs if s.get("words")][:4]) or "None yet"


def best_videos(db: DB) -> str:
    rows = db.all("SELECT spec, views FROM videos WHERE views > 0 ORDER BY views DESC LIMIT 3")
    specs = [(json.loads(r["spec"]), r["views"]) for r in rows]
    return "\n".join(f"{i}. {s['title']} ({views} views): {s['topic']}" for i, (s, views) in enumerate(specs, 1)) or "No numbers yet"


def results(db: DB) -> list[str]:
    """One line for each watched video, oldest first: its numbers next to the choices behind it."""
    lines = []
    for row in db.all("SELECT * FROM videos WHERE views > 0 ORDER BY created_at DESC, part_key DESC LIMIT 60")[::-1]:
        spec = json.loads(row["spec"])
        lines.append(
            f"- {spec['title']} | {row['created_at'][:10]} | {row['views']} views, {row['likes']} likes, {row['comments']} comments"
            + "".join(f", {row[k]:g} {label}" for k, label in WATCH_NUMBERS.items() if row[k] is not None) + f" | {_choices(spec)}")
    return lines


def _choices(spec: dict) -> str:
    if "hook" not in spec or spec.get("manual"):
        return "uploaded by hand"
    series = f"series: {spec['series']} | " if spec.get("series") else ""
    kind = f"{series}surprise: {spec.get('surprise', spec['core_message'])}" if _is_reel(spec) else f"story, part {spec['part_number']} of {spec['total_parts']}"
    return f"{kind} | hook ({spec['hook_type']}): {spec['hook']} | sent to: {spec['share_with']} | topic: {spec['topic']}"
