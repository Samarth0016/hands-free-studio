"""Future release slots and duplicate checks for automatic series production."""
import hashlib
import json
import unicodedata
from datetime import UTC, datetime, time, timedelta
from itertools import count
from pathlib import Path

from .db import DB
from .youtube import PUBLISH_NOTICE

TIMES = (time(9), time(18), time(21))


class DuplicateReel(Exception):
    """The studio already has this topic or rendered file."""


def booked_slots(db: DB) -> set[datetime]:
    return {
        datetime.fromisoformat(row["youtube_publish_at"]).astimezone(UTC)
        for row in db.all("SELECT youtube_publish_at FROM videos WHERE youtube_publish_at != '' AND status != 'Removed from YouTube'")
    }


def next_slot(db: DB, now: datetime) -> datetime:
    booked = booked_slots(db)
    earliest = now.astimezone(UTC) + PUBLISH_NOTICE
    for days in count():
        for hour in TIMES:
            local = datetime.combine(now.date() + timedelta(days=days), hour, now.tzinfo)
            if local.astimezone(UTC) > earliest and local.astimezone(UTC) not in booked:
                return local


def normalized(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())


def existing_topics(db: DB) -> set[str]:
    return {
        key for row in db.all("SELECT spec FROM videos WHERE status != 'Not finished'")
        if (key := normalized(json.loads(row["spec"]).get("topic") or ""))
    }


def verify_unique_file(db: DB, part_key: str) -> None:
    """Compare exact video files, caching fingerprints for previous local reels."""
    row = db.one("SELECT result, content_sha256 FROM videos WHERE part_key = ?", part_key)
    digest = row["content_sha256"]
    if digest:
        return
    path = Path(json.loads(row["result"])["video_path"])
    with path.open("rb") as video:
        digest = hashlib.file_digest(video, "sha256").hexdigest()
    rows = db.all("SELECT part_key, result, content_sha256 FROM videos WHERE part_key != ? AND result != '{}'", part_key)
    for other in rows:
        previous = other["content_sha256"]
        if not previous:
            old_path = json.loads(other["result"]).get("video_path")
            if old_path and Path(old_path).is_file():
                with Path(old_path).open("rb") as old_video:
                    previous = hashlib.file_digest(old_video, "sha256").hexdigest()
                db.update("videos", "part_key", other["part_key"], content_sha256=previous)
        if previous == digest:
            raise DuplicateReel("The same rendered video already exists. It was skipped.")
    db.update("videos", "part_key", part_key, content_sha256=digest)
