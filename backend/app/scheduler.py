"""Runs the two daily jobs without anyone's help: catches up after downtime, retries failures, waits out quotas."""
import asyncio
import contextlib
import json
import logging
from datetime import datetime, time, timedelta
from pathlib import Path

from . import collection, library, pace, prompts, scheduling, view
from .agents import Agents
from .config import Settings
from .crew import AGENTS, WORKERS
from .db import DB, now_iso
from .errors import pause
from .instagram import Instagram
from .media import piper_voice
from .schemas import Lessons, Reel
from .swarm import Production
from .youtube import YouTube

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
        self.agents, self.youtube, self.instagram = Agents(settings), YouTube(settings), Instagram(settings)
        self.wake, self.looked_at = asyncio.Event(), asyncio.Event()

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

    def make_now(self, schedule: dict | None = None) -> None:
        """The button: a new reel from question to YouTube, or another go at one that is paused."""
        if missing := view.missing(self.settings):
            raise CantStart(f"Set up {', '.join(m['label'] for m in missing)} first")
        resolved = None
        if schedule:
            try:
                resolved = scheduling.resolve_window(
                    schedule["start_time"],
                    schedule["end_time"],
                    schedule.get("date"),
                    schedule.get("visibility"),
                    self.settings.tz,
                )
            except ValueError as e:
                raise CantStart(str(e)) from e
        open_runs = self.db.all("SELECT id, status, state FROM runs WHERE status IN ('running', 'retrying', 'waiting')")
        if any(r["status"] == "running" for r in open_runs):
            raise CantStart("A reel is already being made")
        if open_runs:
            if resolved:
                for run in open_runs:
                    state = {**json.loads(run["state"]), "schedule": resolved}
                    self.db.update("runs", "id", run["id"], state=json.dumps(state, ensure_ascii=False))
            self.db.run("UPDATE runs SET next_attempt_at = NULL WHERE status IN ('retrying', 'waiting')")
        else:
            self.new_run("button", schedule=resolved)
        self.wake.set()

    def new_run(self, kind: str, schedule: dict | None = None) -> None:
        today = datetime.now(self.settings.tz).date().isoformat()
        state = json.dumps({"schedule": schedule}, ensure_ascii=False) if schedule else "{}"
        self.db.run("INSERT INTO runs (date, status, started_at, kind, state) VALUES (?, 'running', ?, ?, ?)", today, now_iso(), kind, state)
        for member in [*AGENTS, *WORKERS]:
            if member != "analyst":
                self.db.crew(member, "idle")

    def schedule_video(self, part_key: str, window: dict[str, str]) -> None:
        """Schedule (or reschedule) an existing local video to post in a time window."""
        row = self.db.one("SELECT * FROM videos WHERE part_key = ?", part_key)
        if not row:
            raise KeyError("Video not found")
        if row["youtube_id"]:
            raise ValueError("This video is already on YouTube")
        result = json.loads(row["result"] or "{}")
        video_path = result.get("video_path")
        if not video_path or not Path(video_path).is_file():
            raise ValueError("The video file is missing")
        self.db.update(
            "videos", "part_key", part_key,
            status="Scheduled",
            schedule_start=window["start"],
            schedule_end=window["end"],
            scheduled_at=window["scheduled_at"],
            schedule_visibility=window["visibility"],
            schedule_attempt=0,
            schedule_next_at="",
            schedule_error="",
        )
        title = json.loads(row["spec"]).get("title", part_key)
        self.db.event("uploader", f"Scheduled “{title}” for {window['scheduled_at']}")
        if reached(window["scheduled_at"]):
            self.wake.set()

    def post_now(self, part_key: str) -> None:
        """Trigger immediate upload for a scheduled or local rendered video."""
        if missing := view.missing(self.settings):
            raise CantStart(f"Set up {', '.join(m['label'] for m in missing)} first")
        row = self.db.one("SELECT * FROM videos WHERE part_key = ?", part_key)
        if not row:
            raise KeyError("Video not found")
        if row["youtube_id"]:
            raise ValueError("This video is already on YouTube")
        result = json.loads(row["result"] or "{}")
        video_path = result.get("video_path")
        if not video_path or not Path(video_path).is_file():
            raise ValueError("The video file is missing")
        now = datetime.now(self.settings.tz).isoformat(timespec="seconds")
        visibility = row.get("schedule_visibility") or library.visibility(self.db, self.settings)
        self.db.update(
            "videos", "part_key", part_key,
            status="Scheduled",
            schedule_start=row.get("schedule_start") or now,
            schedule_end=row.get("schedule_end") or now,
            scheduled_at=now,
            schedule_visibility=visibility,
            schedule_attempt=0,
            schedule_next_at="",
            schedule_error="",
        )
        self.wake.set()

    def unschedule_video(self, part_key: str) -> None:
        """Cancel a scheduled post and keep the rendered video locally."""
        row = self.db.one("SELECT * FROM videos WHERE part_key = ?", part_key)
        if not row:
            raise KeyError("Video not found")
        if row["status"] != "Scheduled":
            raise ValueError("This video is not scheduled")
        self.db.update(
            "videos", "part_key", part_key,
            status="Rendered",
            schedule_start="",
            schedule_end="",
            scheduled_at="",
            schedule_visibility="",
            schedule_attempt=0,
            schedule_next_at="",
            schedule_error="",
        )

    def after_restart(self) -> None:
        crew = self.db.get("crew", {})
        for member, info in crew.items():
            if info["status"] == "working":
                self.db.crew(member, "waiting", "Picking up after a restart")

    async def tick(self) -> None:
        now = datetime.now(self.settings.tz)
        await self.analytics(now)
        today = now.date().isoformat()
        for run in self.db.all("SELECT * FROM runs WHERE status IN ('running', 'retrying', 'waiting') ORDER BY id"):
            state = json.loads(run["state"])
            if run["date"] < today and "script" not in state and not state.get("schedule"):
                self.close(run, "A new day started before this run had a script")
            else:
                await self.attempt(run)
        await self.publish_scheduled(now)
        if self.production_due(now):
            self.new_run("daily")
            await self.attempt(self.db.one("SELECT * FROM runs WHERE kind = 'daily' AND date = ?", today))

    async def publish_scheduled(self, now: datetime) -> None:
        """Upload any app-scheduled video whose scheduled time has arrived."""
        rows = self.db.all("SELECT * FROM videos WHERE status = 'Scheduled' ORDER BY scheduled_at, created_at")
        for row in rows:
            if (row.get("schedule_attempt") or 0) >= self.settings.max_attempts:
                continue
            if not row.get("scheduled_at") or datetime.fromisoformat(row["scheduled_at"]) > now:
                continue
            if not reached(row.get("schedule_next_at") or None):
                continue
            spec = Reel(**json.loads(row["spec"]))
            if self.settings.demo:
                self.db.update(
                    "videos", "part_key", row["part_key"],
                    status="Demo, not uploaded",
                    schedule_next_at="",
                    schedule_error="",
                )
                self.db.event("uploader", f"Demo scheduled post “{spec.title}” reached its time")
                continue
            if missing := view.missing(self.settings):
                reason = f"Set up {', '.join(m['label'] for m in missing)} first"
                self.db.update("videos", "part_key", row["part_key"], schedule_error=reason, schedule_next_at=later(10))
                continue
            visibility = row.get("schedule_visibility") or library.visibility(self.db, self.settings)
            try:
                await asyncio.to_thread(self.youtube.upload, self.db, spec, visibility)
                if self.instagram.enabled and (visibility == "public" or self.settings.instagram_upload_when_private):
                    await asyncio.to_thread(self.instagram.upload, self.db, spec)
            except Exception as e:
                if waiting := pause(e):
                    reason, minutes = waiting
                    self.db.update(
                        "videos", "part_key", row["part_key"],
                        status="Scheduled",
                        schedule_error=reason[:500],
                        schedule_next_at=later(minutes),
                    )
                    self.db.event("uploader", f"Scheduled post paused: {reason}", "warn")
                else:
                    log.exception("Scheduled post %s failed", row["part_key"])
                    attempt = (row.get("schedule_attempt") or 0) + 1
                    next_at = "" if attempt >= self.settings.max_attempts else later(RETRY_MINUTES[min(attempt, len(RETRY_MINUTES)) - 1])
                    self.db.update(
                        "videos", "part_key", row["part_key"],
                        status="Scheduled",
                        schedule_attempt=attempt,
                        schedule_error=str(e)[:500],
                        schedule_next_at=next_at,
                    )
                    self.db.event("uploader", f"Scheduled post “{spec.title}” failed: {e}", "error")
            else:
                self.db.update(
                    "videos", "part_key", row["part_key"],
                    status=f"Uploaded ({visibility.title()})",
                    schedule_next_at="",
                    schedule_error="",
                    schedule_attempt=0,
                )
                self.db.event("uploader", f"Posted scheduled video “{spec.title}” ({visibility})")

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
        number = run["attempt"] if run["status"] == "waiting" else run["attempt"] + 1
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
