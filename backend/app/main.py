import asyncio
import logging
import re
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, NaiveDatetime

from . import library, prompts, view
from .config import get_settings
from .crew import AGENTS
from .db import DB
from .errors import QuotaError, SetupError
from .scheduler import CantStart, Scheduler
from .youtube import PUBLISH_NOTICE, PUBLISH_NOTICE_MESSAGE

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


class PublishIn(BaseModel):
    publish_at: NaiveDatetime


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
async def make_now(body: dict | None = None):
    if body:
        raise HTTPException(422, "Send an empty request to create a reel for immediate posting")
    try:
        scheduler.make_now()
    except CantStart as e:
        raise HTTPException(422, str(e)) from e
    return {"started": True}


@app.put("/api/visibility")
def set_visibility(body: VisibilityIn):
    """Who can see the reels that are uploaded from now on."""
    db.set("visibility", body.visibility)
    return {"visibility": body.visibility}


@app.put("/api/videos/{part_key}/youtube-schedule")
def schedule_on_youtube(part_key: str, body: PublishIn):
    row = db.one("SELECT youtube_id FROM videos WHERE part_key = ? AND status != 'Removed from YouTube'", part_key)
    if not row:
        raise HTTPException(404, "Not found")
    if not row["youtube_id"]:
        raise HTTPException(422, "Upload the reel to YouTube as private first")

    local = body.publish_at
    earlier = local.replace(tzinfo=settings.tz)
    later = earlier.replace(fold=1)
    if earlier.utcoffset() != later.utcoffset():
        raise HTTPException(422, "Choose a time outside the daylight saving clock change")
    publish_at = earlier.astimezone(UTC)
    if publish_at <= datetime.now(UTC) + PUBLISH_NOTICE:
        raise HTTPException(422, PUBLISH_NOTICE_MESSAGE)
    try:
        saved = scheduler.youtube.schedule_publish(db, row["youtube_id"], publish_at)
    except (ValueError, SetupError, QuotaError) as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        logging.getLogger(__name__).warning("Could not confirm the YouTube publish time", exc_info=True)
        raise HTTPException(422, "Could not confirm the publish time. Check YouTube Studio before trying again.") from e
    return {"publish_at": saved}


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
