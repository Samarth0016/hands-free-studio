import asyncio
import logging
import re
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from . import library, prompts, scheduling, view
from .config import get_settings
from .crew import AGENTS
from .db import DB, now_iso
from .scheduler import CantStart, Scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = get_settings()
db = DB(settings.root / "studio.db")
scheduler = Scheduler(db, settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    tasks = [asyncio.create_task(job()) for job in (scheduler.forever, scheduler.keep_numbers_fresh, scheduler.stock_up)]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="Shorts swarm", lifespan=lifespan)


@app.middleware("http")
async def only_this_page(request: Request, call_next):
    """There is no login, so another website open in the same browser must not be able to press the buttons."""
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return JSONResponse({"detail": "Only this page can do that"}, 403)
    return await call_next(request)


class PromptIn(BaseModel):
    prompt: str


class VisibilityIn(BaseModel):
    visibility: Literal["private", "unlisted", "public"]


class ScheduleIn(BaseModel):
    start_time: str
    end_time: str
    date: str | None = None
    visibility: Literal["private", "unlisted", "public"] = "public"


class RunIn(BaseModel):
    schedule: ScheduleIn | None = None


def known(agent_id: str) -> str:
    if agent_id not in AGENTS:
        raise HTTPException(404, "No such agent")
    return agent_id


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/state")
def state():
    return view.state(db, settings)


@app.post("/api/runs", status_code=202)
async def make_now(body: RunIn | None = None):
    try:
        scheduler.make_now(body.schedule.model_dump() if body and body.schedule else None)
    except CantStart as e:
        raise HTTPException(422, str(e)) from e
    return {"started": True}


@app.post("/api/scheduled/upload", status_code=201)
async def upload_scheduled_video(
    request: Request,
    title: str,
    start_time: str,
    end_time: str,
    date: str | None = None,
    visibility: Literal["private", "unlisted", "public"] = "public",
    description: str = "",
    hashtags: str = "",
):
    """Save a user-uploaded MP4 in the app and schedule it to post inside the selected time window."""
    try:
        window = scheduling.resolve_window(start_time, end_time, date, visibility, settings.tz)
        part_key = f"SCHED-{uuid.uuid4().hex[:12]}"
        spec = scheduling.build_manual_spec(part_key, title, description, hashtags)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e

    folder = scheduling.folder_for(settings, part_key)
    folder.mkdir(parents=True, exist_ok=True)
    video_path = folder / "video.mp4"
    poster_path = folder / "poster.jpg"
    size = 0
    try:
        with video_path.open("wb") as out:
            async for chunk in request.stream():
                if not chunk:
                    continue
                size += len(chunk)
                if size > scheduling.MAX_UPLOAD_BYTES:
                    raise HTTPException(422, "Video file is larger than 512 MB")
                out.write(chunk)
        if size == 0:
            raise HTTPException(422, "Choose a video file to upload")
        duration = await asyncio.to_thread(scheduling.inspect_and_poster, video_path, poster_path, settings.ffmpeg_timeout_seconds)
    except HTTPException:
        scheduling.cleanup_files(settings, {"part_key": part_key})
        raise
    except ValueError as e:
        scheduling.cleanup_files(settings, {"part_key": part_key})
        raise HTTPException(422, str(e)) from e
    except Exception:
        scheduling.cleanup_files(settings, {"part_key": part_key})
        raise

    db.run(
        "INSERT INTO videos (part_key, run_id, spec, status, result, created_at, schedule_start, schedule_end, scheduled_at, schedule_visibility) "
        "VALUES (?, NULL, ?, 'Scheduled', ?, ?, ?, ?, ?, ?)",
        part_key,
        spec.model_dump_json(),
        scheduling.rendered_record(video_path, poster_path, duration),
        now_iso(),
        window["start"],
        window["end"],
        window["scheduled_at"],
        window["visibility"],
    )
    db.event("uploader", f"Scheduled uploaded video “{spec.title}” for {window['scheduled_at']}")
    scheduler.wake.set()
    row = db.one("SELECT * FROM videos WHERE part_key = ?", part_key)
    return view.scheduled_view(row)


@app.put("/api/videos/{part_key}/schedule")
async def schedule_video(part_key: str, body: ScheduleIn):
    try:
        window = scheduling.resolve_window(body.start_time, body.end_time, body.date, body.visibility, settings.tz)
        scheduler.schedule_video(part_key, window)
    except KeyError as e:
        raise HTTPException(404, "Not found") from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return view.scheduled_view(db.one("SELECT * FROM videos WHERE part_key = ?", part_key))


@app.post("/api/videos/{part_key}/post", status_code=202)
async def post_video_now(part_key: str):
    try:
        scheduler.post_now(part_key)
    except KeyError as e:
        raise HTTPException(404, "Not found") from e
    except (CantStart, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    return {"posting": True}


@app.delete("/api/videos/{part_key}/schedule")
def unschedule_video(part_key: str):
    try:
        scheduler.unschedule_video(part_key)
    except KeyError as e:
        raise HTTPException(404, "Not found") from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"unscheduled": True}


@app.delete("/api/videos/{part_key}")
def delete_unposted_video(part_key: str):
    row = db.one("SELECT * FROM videos WHERE part_key = ?", part_key)
    if not row:
        raise HTTPException(404, "Not found")
    if row["youtube_id"]:
        raise HTTPException(422, "Videos already on YouTube cannot be deleted here")
    scheduling.cleanup_files(settings, row)
    db.run("DELETE FROM videos WHERE part_key = ?", part_key)
    return {"deleted": True}


@app.put("/api/visibility")
def set_visibility(body: VisibilityIn):
    """Who can see the reels that are uploaded from now on."""
    db.set("visibility", body.visibility)
    return {"visibility": body.visibility}


@app.post("/api/numbers", status_code=202)
async def read_numbers():
    """Somebody opened the page or came back to it, perhaps from making a reel public on YouTube."""
    scheduler.looked_at.set()
    return {"asked": True}


@app.get("/api/runs/{run_id}/scenes/{beat}.jpg")
def scene(run_id: int, beat: int):
    path = library.scene(library.folder(settings, run_id), beat)
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/api/prompts")
def list_prompts():
    return [prompts.item(db, a) for a in AGENTS]


@app.put("/api/prompts/{agent_id}")
def save_prompt(agent_id: str, body: PromptIn):
    try:
        return prompts.save(db, known(agent_id), body.prompt)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/prompts/{agent_id}/reset")
def reset_prompt(agent_id: str):
    return prompts.reset(db, known(agent_id))


@app.get("/api/media/{name}")
def media(name: str):
    match = re.fullmatch(r"([A-Za-z0-9_-]+)\.(mp4|jpg)", name)
    path = view.media_path(db, match[1], match[2]) if match else None
    if not path or not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="video/mp4" if match[2] == "mp4" else "image/jpeg")
