"""What the page shows. Read only."""
import json
import re
from datetime import datetime, time, timedelta
from pathlib import Path

from . import library, pace, series
from .config import Settings
from .db import DB

NEWEST = 60  # reels on the page


def missing(settings: Settings) -> list[dict]:
    """What has to be set up before a reel can be made."""
    if settings.demo:
        return []
    client = bool(settings.google_client_id and settings.google_client_secret)
    ig_partial = bool(settings.instagram_access_token) ^ bool(settings.instagram_account_id)
    items = [{"label": label, "hint": hint} for ok, label, hint in (
        (settings.gemini_api_key or settings.openai_api_key, "Gemini or OpenAI", "Set GEMINI_API_KEY (free) or OPENAI_API_KEY in .env"),
        (client and settings.google_token_path.is_file(), "YouTube sign-in",
         "Run: docker compose run --rm --service-ports signin" if client else "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env"),
    ) if not ok]
    if ig_partial:
        items.append({
            "label": "Instagram setup",
            "hint": "Set both INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_ACCOUNT_ID in .env (or leave both blank to skip Instagram)",
        })
    return items


def next_reel(at: str, now: datetime, handled_today: bool) -> str:
    reel = datetime.combine(now.date(), time.fromisoformat(at), now.tzinfo)
    if handled_today or reel <= now:
        reel = datetime.combine(now.date() + timedelta(days=1), time.fromisoformat(at), now.tzinfo)
    return reel.isoformat()


def run_view(row: dict, db: DB, settings: Settings) -> dict:
    state = json.loads(row["state"])
    crew = db.get("crew", {})
    filming = db.get("filming", {})
    if filming.get("run") != row["id"]:
        filming = {}
    percent, minutes = pace.estimate(state.get("clock", {}), db.get("pace", {}), filming.get("share", 0))
    working = [crew[m]["detail"] for m in pace.STEP_OF if crew.get(m, {}).get("status") == "working"]
    script = state.get("script") or {}
    video = db.one("SELECT status, scheduled_at FROM videos WHERE run_id = ?", row["id"])
    return {
        **{k: row[k] for k in ("id", "status", "started_at", "finished_at")},
        "goes_on_at": row["next_attempt_at"],
        "scheduled_at": video["scheduled_at"] if video and video["status"] == "Scheduled" else None,
        "schedule_missed": bool(video and video["status"] == "Rendered" and state.get("schedule_missed")),
        # Errors from the system itself mean nothing to the person who reads the page.
        "problem": "" if re.search(r"\[Errno|Traceback|\w(Error|Exception)\b", row["error"]) else row["error"],
        "ideas": [i["question"] for i in state.get("ideas", [])],
        "question": script.get("question", ""),
        "doing": working[-1] if working else "",
        "percent": percent, "minutes_left": minutes,
        "scenes": [{
            "text": beat["display"], "picture": picture(library.folder(settings, row["id"]), row["id"], n), "filmed": filming.get("scenes", {}).get(str(n), 0),
        } for n, beat in enumerate(script.get("beats", []))],
    }


def picture(folder: Path, run_id: int, beat: int) -> str:
    path = library.scene(folder, beat)
    # The time in the address makes the browser fetch a picture again when the director has improved the scene.
    return f"/api/runs/{run_id}/scenes/{beat}.jpg?t={path.stat().st_mtime_ns // 1_000_000}" if path.is_file() else ""


def video_view(row: dict) -> dict:
    spec = json.loads(row["spec"])
    result, seen_by = json.loads(row["result"]), re.fullmatch(r"Uploaded \((\w+)\)", row["status"])
    here = bool(result) and Path(result["video_path"]).is_file()
    return {
        "id": row["part_key"], "title": spec["title"], "made_at": row["created_at"],
        "youtube_id": row["youtube_id"], "instagram_id": row.get("instagram_id", ""), "instagram_url": row.get("instagram_url", ""),
        "visibility": seen_by[1].lower() if seen_by else "",
        **{k: row[k] for k in ("views", "likes", "watched")},
        # A reel that was uploaded by hand has no file here, only its picture on YouTube.
        "video": f"/api/media/{row['part_key']}.mp4" if here else "",
        "poster": f"/api/media/{row['part_key']}.jpg" if here else row["thumbnail"],
        "can_schedule": here and not row["youtube_id"],
        "manual": bool(spec.get("manual")),
    }


def scheduled_view(row: dict) -> dict:
    spec = json.loads(row["spec"])
    result = json.loads(row["result"] or "{}")
    here = bool(result) and Path(result["video_path"]).is_file()
    poster_here = bool(result) and bool(result.get("poster_path")) and Path(result["poster_path"]).is_file()
    return {
        "id": row["part_key"],
        "title": spec["title"],
        "description": spec.get("description", ""),
        "hashtags": spec.get("hashtags", ""),
        "made_at": row["created_at"],
        "schedule_start": row.get("schedule_start", ""),
        "schedule_end": row.get("schedule_end", ""),
        "scheduled_at": row.get("scheduled_at", ""),
        "visibility": row.get("schedule_visibility") or "public",
        "error": "" if re.search(r"\[Errno|Traceback|\w(Error|Exception)\b", row.get("schedule_error") or "") else (row.get("schedule_error") or ""),
        "attempts": row.get("schedule_attempt") or 0,
        "video": f"/api/media/{row['part_key']}.mp4" if here else "",
        "poster": f"/api/media/{row['part_key']}.jpg" if poster_here else "",
        "manual": bool(spec.get("manual")),
    }


def media_path(db: DB, part_key: str, kind: str) -> Path | None:
    row = db.one("SELECT result FROM videos WHERE part_key = ?", part_key)
    result = json.loads(row["result"]) if row else {}
    return Path(result["video_path" if kind == "mp4" else "poster_path"]) if result else None


def state(db: DB, settings: Settings) -> dict:
    now = datetime.now(settings.tz)
    # Runs from the time of the stories have no clock, and nobody needs to hear about them any more.
    run = db.one("SELECT * FROM runs WHERE finished_at IS NULL OR state LIKE '%\"clock\"%' ORDER BY status = 'running' DESC, id DESC LIMIT 1")
    made_today = db.one("SELECT id FROM runs WHERE kind = 'daily' AND date = ?", now.date().isoformat())
    finished = "(youtube_id != '' AND status != 'Removed from YouTube') OR status IN ('Rendered', 'Demo, not uploaded')"
    return {
        "now": now.isoformat(timespec="seconds"), "timezone": settings.timezone, "demo": settings.demo,
        "instagram_enabled": bool(settings.instagram_access_token and settings.instagram_account_id),
        "channel": db.get("channel") or {"name": settings.channel_handle.removeprefix("@"), "handle": settings.channel_handle},
        "visibility": library.visibility(db, settings),
        "series": series.view(db, settings, json.loads(run["state"]) if run and not run["finished_at"] else {}),
        "missing": missing(settings),
        "next_reel": next_reel(settings.production_time, now, bool(made_today)), "usual_minutes": pace.estimate({}, db.get("pace", {}), 0)[1],
        "run": run_view(run, db, settings) if run else None,
        "scheduled": [scheduled_view(r) for r in db.all("SELECT * FROM videos WHERE status = 'Scheduled' ORDER BY scheduled_at ASC, created_at ASC")],
        "reels": [video_view(r) for r in db.all(f"SELECT * FROM videos WHERE {finished} ORDER BY created_at DESC, part_key DESC LIMIT {NEWEST}")],
        "totals": db.one(f"SELECT COUNT(*) AS reels, COALESCE(SUM(views), 0) AS views FROM videos WHERE {finished}"),
    }
