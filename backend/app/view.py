"""What the page shows. Read only."""
import json
from datetime import datetime, time, timedelta
from pathlib import Path

from .config import Settings
from .crew import AGENTS, WORKERS
from .db import DB


def setup(settings: Settings) -> list[dict]:
    if settings.demo:
        return []

    def item(key: str, label: str, ok: bool, hint: str) -> dict:
        return {"key": key, "label": label, "ok": ok, "required": True, "hint": hint}

    client = bool(settings.google_client_id and settings.google_client_secret)
    return [
        item("scripts", "Gemini or OpenAI", bool(settings.gemini_api_key or settings.openai_api_key),
             "Set GEMINI_API_KEY (free) or OPENAI_API_KEY in .env"),
        item("cloudflare", "Cloudflare Workers AI", bool(settings.cloudflare_account_id and settings.cloudflare_api_token),
             "Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env"),
        item("sheet", "Google Sheet", bool(settings.google_sheet_id), "Set GOOGLE_SHEET_ID in .env"),
        item("google", "Google sign-in", client and settings.google_token_path.is_file(),
             "Run: docker compose run --rm --service-ports signin" if client else "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env"),
    ]


def missing(settings: Settings) -> list[str]:
    return [i["label"] for i in setup(settings) if not i["ok"]]


def next_call(at: str, now: datetime, handled_today: bool) -> str:
    call = datetime.combine(now.date(), time.fromisoformat(at), now.tzinfo)
    if handled_today or call <= now:
        call = datetime.combine(now.date() + timedelta(days=1), time.fromisoformat(at), now.tzinfo)
    return call.isoformat()


def run_view(row: dict | None, settings: Settings) -> dict | None:
    if not row:
        return None
    state = json.loads(row["state"])
    scores, chosen = state.get("scores", []), state.get("chosen")
    candidates = [{
        "title": s["series_title"], "premise": s["topic"], "score": scores[i] if i < len(scores) else None, "chosen": i == chosen,
    } for i, s in enumerate(state.get("stories", []))]
    story = state.get("story") or {}
    return {
        **{k: row[k] for k in ("id", "date", "status", "attempt", "error", "next_attempt_at", "started_at", "finished_at")},
        "max_attempts": settings.max_attempts, "candidates": candidates,
        "series_title": story.get("series_title", ""), "core_message": story.get("core_message", ""),
    }


def video_view(row: dict) -> dict:
    spec, result = json.loads(row["spec"]), json.loads(row["result"])
    ready = bool(result) and Path(result["video_path"]).is_file()
    media = f"/api/media/{row['part_key']}"
    uploaded = bool(row["youtube_id"])
    return {
        "part_key": row["part_key"], "title": spec["title"], "part_label": spec["part_label"], "series_title": spec["series_title"],
        "date": row["part_key"][4:14], "status": row["status"],
        "youtube_url": f"https://youtube.com/shorts/{row['youtube_id']}" if uploaded else "", "drive_url": row["drive_url"],
        **{k: row[k] if uploaded else None for k in ("views", "likes", "comments")},
        "duration": result.get("duration"), "file_url": f"{media}.mp4" if ready else "", "poster_url": f"{media}.jpg" if ready else "",
    }


def media_path(db: DB, part_key: str, kind: str) -> Path | None:
    row = db.one("SELECT result FROM videos WHERE part_key = ?", part_key)
    result = json.loads(row["result"]) if row else {}
    return Path(result["video_path" if kind == "mp4" else "poster_path"]) if result else None


def state(db: DB, settings: Settings) -> dict:
    now = datetime.now(settings.tz)
    today = now.date().isoformat()
    run = db.one("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
    daily = db.one("SELECT * FROM runs WHERE kind = 'daily' ORDER BY date DESC LIMIT 1")
    job = db.get("analytics", {})
    crew = db.get("crew", {})
    blank = {"status": "idle", "detail": "", "started_at": None, "finished_at": None}
    members = [(i, name, "agent", role) for i, (name, role, _) in AGENTS.items()]
    members += [(i, name, "worker", role) for i, (name, role) in WORKERS.items()]
    last_status = {"done": "done", "failed": "failed", "waiting": "waiting"}.get(daily["status"]) if daily else None
    return {
        "now": now.isoformat(timespec="seconds"), "timezone": settings.timezone, "demo": settings.demo, "privacy": settings.youtube_privacy,
        "setup": setup(settings),
        "schedule": {
            "analytics": {
                "time": settings.analytics_time, "last": job.get("last"), "last_status": job.get("status"),
                "next": next_call(settings.analytics_time, now, job.get("date") == today and job.get("status") in ("done", "skipped"))},
            "production": {
                "time": settings.production_time, "last": daily["started_at"] if daily else None, "last_status": last_status,
                "next": next_call(settings.production_time, now, bool(daily) and daily["date"] == today)},
        },
        "agents": [{"id": i, "name": n, "kind": k, "role": r, **(crew.get(i) or blank)} for i, n, k, r in members],
        "run": run_view(run, settings),
        "events": db.all("SELECT * FROM events ORDER BY id DESC LIMIT 60"),
        "videos": [video_view(r) for r in db.all("SELECT * FROM videos ORDER BY created_at DESC, part_key DESC LIMIT 12")],
    }
