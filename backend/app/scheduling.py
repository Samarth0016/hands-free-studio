"""App-side scheduled posting: validates time windows (e.g. 11:00 to 11:30) and manages uploaded scheduled videos."""
import json
import random
import re
import shutil
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import Settings
from .media import ffmpeg
from .schemas import Reel, Rendered

VALID_VISIBILITIES = ("public", "unlisted", "private")
MAX_UPLOAD_BYTES = 512 * 1024 * 1024


def _clean(text: str) -> str:
    return re.sub(r"[<>]", "", text).strip()


def _hashtags(raw: str) -> str:
    if not raw.strip():
        return "#Shorts"
    words = [re.sub(r"[^\w]", "", token) for token in raw.replace(",", " ").split()]
    tags = list(dict.fromkeys(f"#{w}" for w in words if w))
    return " ".join(tags) or "#Shorts"


def _parse_time(value: str, label: str) -> time:
    try:
        return time.fromisoformat(value.strip())
    except ValueError as e:
        raise ValueError(f"Invalid {label}: use HH:MM (e.g. 11:00)") from e


def resolve_window(
    start_time: str,
    end_time: str,
    date_str: str | None,
    visibility: str | None,
    tz: ZoneInfo,
    now: datetime | None = None,
) -> dict[str, str]:
    """Resolve a start..end time window into concrete timezone-aware ISO timestamps and target post time."""
    current = (now or datetime.now(tz)).astimezone(tz)
    start_t = _parse_time(start_time, "start time")
    end_t = _parse_time(end_time, "end time")
    vis = (visibility or "public").strip().lower()
    if vis not in VALID_VISIBILITIES:
        raise ValueError("Visibility must be public, unlisted, or private")

    if date_str and date_str.strip():
        try:
            day = date.fromisoformat(date_str.strip())
        except ValueError as e:
            raise ValueError("Invalid date: use YYYY-MM-DD") from e
        start_dt = datetime.combine(day, start_t, tz)
        end_dt = datetime.combine(day, end_t, tz)
        if end_dt < start_dt:
            raise ValueError("End time must be at or after start time")
        if end_dt <= current:
            raise ValueError("That time window has already passed")
    else:
        day = current.date()
        start_dt = datetime.combine(day, start_t, tz)
        end_dt = datetime.combine(day, end_t, tz)
        if end_dt < start_dt:
            raise ValueError("End time must be at or after start time")
        if end_dt <= current:
            day = day + timedelta(days=1)
            start_dt = datetime.combine(day, start_t, tz)
            end_dt = datetime.combine(day, end_t, tz)

    floor = max(start_dt, current)
    span = max(0, int((end_dt - floor).total_seconds()))
    chosen = floor + timedelta(seconds=random.randint(0, span)) if span > 0 else end_dt
    return {
        "start": start_dt.isoformat(timespec="seconds"),
        "end": end_dt.isoformat(timespec="seconds"),
        "scheduled_at": chosen.isoformat(timespec="seconds"),
        "visibility": vis,
    }


def build_manual_spec(part_key: str, title: str, description: str = "", hashtags_text: str = "") -> Reel:
    """Build a Reel metadata record for a user-uploaded scheduled video."""
    cleaned_title = _clean(title)[:95]
    if not cleaned_title:
        raise ValueError("Title is required")
    return Reel(
        part_key=part_key,
        series_title=cleaned_title,
        title=cleaned_title,
        hook=cleaned_title,
        hook_type="direct_claim",
        topic=cleaned_title,
        core_message="",
        surprise="",
        share_with="",
        words="",
        sources=[],
        description=_clean(description),
        hashtags=_hashtags(hashtags_text),
        filename=f"{part_key}.mp4",
        manual=True,
    )


def inspect_and_poster(video_path: Path, poster_path: Path, timeout: float) -> float:
    """Validate an uploaded MP4 with ffprobe and extract a poster frame."""
    try:
        info = ffmpeg.probe(video_path, timeout)
    except ffmpeg.MediaError as e:
        raise ValueError("That file could not be read as a video") from e
    video_stream = ffmpeg.stream(info, "video")
    if not video_stream:
        raise ValueError("The uploaded file has no video track")
    duration = float(info.get("format", {}).get("duration") or video_stream.get("duration") or 0.0)
    seek = min(0.5, max(0.0, duration / 4)) if duration > 0 else 0.0
    try:
        ffmpeg.run(["-ss", f"{seek:.2f}", "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(poster_path)], timeout)
    except ffmpeg.MediaError:
        ffmpeg.run(["-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(poster_path)], timeout)
    return round(duration, 2)


def folder_for(settings: Settings, part_key: str) -> Path:
    return settings.root / "scheduled" / part_key


def rendered_record(video_path: Path, poster_path: Path, duration: float) -> str:
    return Rendered(video_path=str(video_path), poster_path=str(poster_path), duration=duration, speaker="").model_dump_json()


def cleanup_files(settings: Settings, row: dict) -> None:
    """Delete local files for a cancelled/deleted manual upload."""
    part_key = row["part_key"]
    sched_dir = folder_for(settings, part_key)
    if sched_dir.is_dir():
        shutil.rmtree(sched_dir, ignore_errors=True)
    result = json.loads(row.get("result") or "{}")
    for key in ("video_path", "poster_path"):
        path = result.get(key)
        if path:
            Path(path).unlink(missing_ok=True)
