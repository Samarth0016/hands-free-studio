import asyncio
import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import prompts, view
from .config import get_settings
from .crew import AGENTS
from .db import DB
from .scheduler import Scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = get_settings()
db = DB(settings.root / "studio.db")
scheduler = Scheduler(db, settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(scheduler.forever())
    yield
    task.cancel()


app = FastAPI(title="Shorts swarm", lifespan=lifespan)


class PromptIn(BaseModel):
    prompt: str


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
