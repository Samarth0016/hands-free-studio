"""Runs the two daily jobs without anyone's help: catches up after downtime, retries failures, waits out quotas."""
import asyncio
import contextlib
import json
import logging
from datetime import datetime, time, timedelta
from functools import partial
from pathlib import Path

from . import auto_publish, collection, library, model_usage, pace, prompts, view
from .agents import Agents
from .config import Settings
from .crew import AGENTS, WORKERS
from .db import DB, now_iso
from .errors import pause
from .instagram import Instagram
from .media import piper_voice
from .schemas import Lessons
from .swarm import Production
from .youtube import MAX_SCHEDULED, YouTube, scheduled_count

log = logging.getLogger(__name__)
TICK_SECONDS = 15
RETRY_MINUTES = (10, 30)
# The views on the page are read again after this many seconds, or when somebody comes back to the page.
NUMBERS_SECONDS, NUMBERS_PAUSE = 1800, 60


def clock(text: str) -> time:
    return time.fromisoformat(text)


def later(minutes: int) -> str:
    return (datetime.now().astimezone() + timedelta(minutes=minutes)).isoformat(timespec="seconds")


def reached(moment: str | None) -> bool:
    return not moment or datetime.fromisoformat(moment) <= datetime.now().astimezone()


class CantStart(Exception):
    """Why the button can't start a video right now, in words for the page."""


class Scheduler:
    def __init__(self, db: DB, settings: Settings):
        self.db, self.settings = db, settings
        self.agents = Agents(settings, partial(model_usage.record, db, 'text'))
        self.youtube, self.instagram = YouTube(settings), Instagram(settings)
        self.wake, self.looked_at = asyncio.Event(), asyncio.Event()
        self.calendar_ready = False
        self.calendar_retry_at = None
        self.publication_check_at = None

    async def forever(self) -> None:
        self.after_restart()
        if not self.settings.demo:
            try:
                await asyncio.to_thread(piper_voice.ensure, self.settings)
            except Exception as e:  # the run itself tries again
                self.db.event("voice", f"Could not fetch the Hindi voice yet: {e}", "warn")
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("Scheduler tick failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.wake.wait(), TICK_SECONDS)
            self.wake.clear()

    async def keep_numbers_fresh(self) -> None:
        """Views, likes and visibility for the page, also while a reel is being made."""
        while True:
            self.looked_at.clear()
            if not self.settings.demo and not view.missing(self.settings):
                try:
                    await asyncio.to_thread(self.youtube.sync_numbers, self.db)
                except Exception as e:
                    log.warning("YouTube gave no new numbers: %s", e)
            await asyncio.sleep(NUMBERS_PAUSE)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.looked_at.wait(), NUMBERS_SECONDS)

    async def stock_up(self) -> None:
        """Have the starter set of 3D models on the disk before a reel asks for it. What is still missing then is fetched when a scene uses it."""
        if self.settings.demo:
            return
        for minutes in (0, 10, 60, 360):  # the internet can be away for a while
            await asyncio.sleep(minutes * 60)
            try:
                if not (missing := await asyncio.to_thread(collection.stock_up, self.settings)):
                    return
                log.warning("%s of the starter 3D models are still missing", missing)
            except Exception as e:
                log.warning("The starter set of 3D models could not be fetched: %s", e)

    def make_now(self) -> None:
        """The button: a new reel from question to YouTube, or another go at one that is paused."""
        if self.settings.youtube_auto_schedule and not self.settings.demo:
            raise CantStart("The studio is creating and scheduling reels automatically")
        if missing := view.missing(self.settings):
            raise CantStart(f"Set up {', '.join(m['label'] for m in missing)} first")
        open_runs = self.db.all("SELECT status FROM runs WHERE status IN ('running', 'retrying', 'waiting')")
        if any(r["status"] == "running" for r in open_runs):
            raise CantStart("A reel is already being made")
        if open_runs:
            self.db.run("UPDATE runs SET next_attempt_at = NULL WHERE status IN ('retrying', 'waiting')")
        else:
            self.new_run("button")
        self.wake.set()

    def new_run(self, kind: str) -> None:
        today = datetime.now(self.settings.tz).date().isoformat()
        self.db.run("INSERT INTO runs (date, status, started_at, kind) VALUES (?, 'running', ?, ?)", today, now_iso(), kind)
        for member in [*AGENTS, *WORKERS]:
            if member != "analyst":
                self.db.crew(member, "idle")

    def after_restart(self) -> None:
        crew = self.db.get("crew", {})
        for member, info in crew.items():
            if info["status"] == "working":
                self.db.crew(member, "waiting", "Picking up after a restart")

    async def tick(self) -> None:
        now = datetime.now(self.settings.tz)
        await self.analytics(now)
        automatic = self.settings.youtube_auto_schedule and not self.settings.demo
        today = now.date().isoformat()
        if automatic and self.calendar_ready:
            await self.refresh_due_publications()
        for run in self.db.all("SELECT * FROM runs WHERE status IN ('running', 'retrying', 'waiting') ORDER BY id"):
            state = json.loads(run["state"])
            if automatic and run["kind"] != "automatic" and not state.get("keep_local") and not self.db.one(
                "SELECT 1 FROM videos WHERE run_id = ? AND (youtube_tried OR youtube_id != '' OR instagram_id != '')", run["id"],
            ):
                # Reuse work that has not started posting when switching the studio to automatic scheduling.
                self.db.update("runs", "id", run["id"], kind="automatic")
                run["kind"] = "automatic"
            if run["kind"] == "automatic":
                if not automatic or view.missing(self.settings) or not await self.refresh_calendar():
                    continue
            elif run["date"] < today and "script" not in state and not state.get("keep_local"):
                self.close(run, "A new day started before this run had a script")
                continue
            await self.attempt(run)
        if automatic:
            await self.fill_calendar()
        elif self.production_due(now):
            self.new_run("daily")
            await self.attempt(self.db.one("SELECT * FROM runs WHERE kind = 'daily' AND date = ?", today))

    async def fill_calendar(self) -> None:
        if self.db.one("SELECT 1 FROM runs WHERE status IN ('running', 'retrying', 'waiting')") or view.missing(self.settings):
            return
        last = self.db.one("SELECT status, finished_at FROM runs WHERE kind = 'automatic' ORDER BY id DESC LIMIT 1")
        now = datetime.now(self.settings.tz)
        if last and last["status"] == "failed" and now - datetime.fromisoformat(last["finished_at"]) < timedelta(minutes=10):
            return
        if await self.refresh_calendar() and scheduled_count(self.db) < MAX_SCHEDULED:
            self.new_run("automatic")
            await self.attempt(self.db.one("SELECT * FROM runs WHERE kind = 'automatic' ORDER BY id DESC LIMIT 1"))

    async def refresh_due_publications(self) -> None:
        if not reached(self.publication_check_at):
            return
        if not self.db.one(
            "SELECT 1 FROM videos WHERE youtube_id != '' AND youtube_publish_at != '' AND status != 'Removed from YouTube' "
            "AND julianday(youtube_publish_at) <= julianday(?)",
            now_iso(),
        ):
            return
        self.publication_check_at = later(5)
        try:
            await asyncio.to_thread(self.youtube.refresh_due_publications, self.db)
        except Exception as e:
            log.warning("YouTube publication check failed: %s", e)

    async def refresh_calendar(self) -> bool:
        if self.calendar_ready or not reached(self.calendar_retry_at):
            return self.calendar_ready
        try:
            await asyncio.to_thread(self.youtube.sync_numbers, self.db)
        except Exception as e:
            self.calendar_retry_at = later(5)
            self.db.event("uploader", f"Waiting to read the YouTube schedule: {e}", "warn")
            return False
        self.calendar_ready = True
        return True

    # --- production ---

    def production_due(self, now: datetime) -> bool:
        if self.db.one("SELECT id FROM runs WHERE kind = 'daily' AND date = ?", now.date().isoformat()):
            return False
        if self.settings.demo:
            return True
        return now.time() >= clock(self.settings.production_time) and not view.missing(self.settings)

    async def attempt(self, run: dict) -> None:
        state = json.loads(run["state"])
        if not reached(run["next_attempt_at"]) and not self.signed_in_since(state.get("paused_at")):
            return
        # A pause is not a failure, so it does not use up an attempt.
        resuming = run["status"] == "waiting" or (run["kind"] == "automatic" and run["status"] == "running" and run["attempt"])
        number = run["attempt"] if resuming else run["attempt"] + 1
        if number > self.settings.max_attempts:
            return self.close(run, run["error"] or "The run kept being interrupted")
        self.db.update("runs", "id", run["id"], status="running", attempt=number, next_attempt_at=None, error="")
        production = Production(self.db, self.settings, self.agents, self.youtube, run, instagram=self.instagram)
        if state.get("clock", {}).get("since"):  # the app was closed in the middle of a step
            production.keep(clock=pace.stop(state["clock"], count=False))
        if "prompts" not in production.state:
            production.keep(prompts=prompts.snapshot(self.db))
        try:
            await production.produce()
        except auto_publish.DuplicateReel as e:
            self.db.run("UPDATE videos SET status = 'Not finished' WHERE run_id = ? AND youtube_id = ''", run["id"])
            self.stop_crew("failed", str(e))
            return self.close(run, str(e))
        except Exception as e:
            production.keep(clock=pace.stop(production.state.get("clock", {})))
            if waiting := pause(e):
                reason, minutes = waiting
                self.stop_crew("waiting", reason)
                production.keep(paused_at=now_iso())
                return self.db.update("runs", "id", run["id"], status="waiting", error=reason, next_attempt_at=later(minutes))
            log.exception("Attempt %s of run %s failed", number, run["date"])
            self.stop_crew("failed", str(e))
            if number >= self.settings.max_attempts:
                return self.close(run, str(e))
            wait = RETRY_MINUTES[min(number, len(RETRY_MINUTES)) - 1]
            self.db.update("runs", "id", run["id"], status="retrying", error=str(e)[:500], next_attempt_at=later(wait))
        else:
            self.db.update("runs", "id", run["id"], status="done", finished_at=now_iso(), error="")
            clock = pace.start(production.state["clock"], "done")
            if not clock["broken"]:
                self.db.set("pace", clock["took"])
            self.clean_up(run)

    def signed_in_since(self, paused_at: str | None) -> bool:
        path = self.settings.google_token_path
        return bool(paused_at) and path.is_file() and path.stat().st_mtime > datetime.fromisoformat(paused_at).timestamp()

    def close(self, run: dict, reason: str) -> None:
        self.db.update("runs", "id", run["id"], status="failed", error=reason[:500], finished_at=now_iso(), next_attempt_at=None)
        self.db.run("UPDATE videos SET status = 'Not finished' WHERE run_id = ? AND status = 'Rendering'", run["id"])
        self.clean_up(run)

    def stop_crew(self, status: str, reason: str) -> None:
        for member, info in self.db.get("crew", {}).items():
            if info["status"] == "working":
                self.db.crew(member, status, reason)
                self.db.event(member, reason, "warn" if status == "waiting" else "error")

    def clean_up(self, run: dict) -> None:
        """The finished reel stays. The voice, the scenes and the clips it was made from go."""
        rows = [json.loads(r["result"]) for r in self.db.all("SELECT result FROM videos WHERE run_id = ?", run["id"])]
        finished = {Path(r[kind]).name for r in rows if r for kind in ("video_path", "poster_path")}
        folder = library.folder(self.settings, run["id"])
        for item in list(folder.iterdir()) if folder.is_dir() else ():
            if item.name not in finished:
                item.unlink(missing_ok=True)

    # --- analytics ---

    async def analytics(self, now: datetime) -> None:
        job = self.db.get("analytics", {})
        today = now.date().isoformat()
        if job.get("date") != today:
            job = {**job, "date": today, "status": None, "attempts": 0, "next": None}
        if self.settings.demo or now.time() < clock(self.settings.analytics_time):
            return
        if job["status"] in ("done", "skipped") or job["attempts"] >= self.settings.max_attempts or not reached(job["next"]):
            return
        if view.missing(self.settings):
            return
        self.db.crew("analyst", "working", "Reading views, likes and comments")
        try:
            job["status"], message = await self.analyse()
            self.db.crew("analyst", "done", message)
            self.db.event("analyst", message)
        except Exception as e:
            if waiting := pause(e):
                job |= {"status": "waiting", "next": later(waiting[1])}
                self.stop_crew("waiting", waiting[0])
            else:
                log.exception("Analytics failed")
                job |= {"status": "failed", "attempts": job["attempts"] + 1, "next": later(RETRY_MINUTES[0])}
                self.stop_crew("failed", str(e))
        self.db.set("analytics", {**job, "last": now_iso()})

    async def analyse(self) -> tuple[str, str]:
        await asyncio.to_thread(self.youtube.sync_numbers, self.db)
        results = library.results(self.db)
        if not results:
            return "skipped", "No views to learn from yet"
        self.db.crew("analyst", "working", f"Studying {len(results)} videos")
        lessons = await self.agents.ask(prompts.current(self.db, "analyst")[1], (
            f"Today is {datetime.now(self.settings.tz):%d %B %Y}. Numbers for each video, oldest first:\n" + "\n".join(results) + "\n\n"
            "Give two to four short points for each list."
        ), Lessons, fast=True)
        self.db.set("lessons", "\n".join([
            *(f"Works: {x}" for x in lessons.what_works), *(f"Avoid: {x}" for x in lessons.what_to_avoid),
            f"Try next: {lessons.next_experiment}"]))
        return "done", f"Read {len(results)} videos. Try next: {lessons.next_experiment}"
