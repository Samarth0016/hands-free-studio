"""Runs the two daily jobs without anyone's help: catches up after downtime, retries failures, waits out quotas."""
import asyncio
import contextlib
import json
import logging
import shutil
from datetime import date, datetime, time, timedelta

from . import prompts, view
from .config import Settings
from .crew import AGENTS, WORKERS
from .db import DB, now_iso
from .errors import QuotaError, SetupError
from .google_tools import Google
from .llm import LLM
from .media import kokoro_voice
from .schemas import Lessons
from .swarm import Production

log = logging.getLogger(__name__)
TICK_SECONDS = 15
RETRY_MINUTES = (10, 30)
SETUP_WAIT_MINUTES = 15
WATCH_NUMBERS = {"Watched %": "average percent watched", "Shares": "shares", "New Followers": "new followers"}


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
        self.llm, self.google = LLM(settings), Google(settings)
        self.wake = asyncio.Event()

    async def forever(self) -> None:
        self.after_restart()
        if not self.settings.demo:
            try:
                await asyncio.to_thread(kokoro_voice.ensure, self.settings)
            except Exception as e:  # the run itself tries again
                self.db.event("voice", f"Could not fetch the Hindi voices yet: {e}", "warn")
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("Scheduler tick failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.wake.wait(), TICK_SECONDS)
            self.wake.clear()

    def make_now(self) -> None:
        """The button: a new story from script to YouTube, or another go at one that is paused."""
        if missing := view.missing(self.settings):
            raise CantStart(f"Set up {', '.join(missing)} first")
        open_runs = self.db.all("SELECT status FROM runs WHERE status IN ('running', 'retrying', 'waiting')")
        if any(r["status"] == "running" for r in open_runs):
            raise CantStart("A video is already being made")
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
        today = now.date().isoformat()
        for run in self.db.all("SELECT * FROM runs WHERE status IN ('running', 'retrying', 'waiting') ORDER BY id"):
            if run["date"] < today and "story" not in json.loads(run["state"]):
                self.close(run, "A new day started before this run had a story")
            else:
                await self.attempt(run)
        if self.production_due(now):
            self.new_run("daily")
            await self.attempt(self.db.one("SELECT * FROM runs WHERE kind = 'daily' AND date = ?", today))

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
        # A pause for setup or quota is not a failure, so it does not use up an attempt.
        number = run["attempt"] if run["status"] == "waiting" else run["attempt"] + 1
        if number > self.settings.max_attempts:
            return self.close(run, run["error"] or "The run kept being interrupted")
        self.db.update("runs", "id", run["id"], status="running", attempt=number, next_attempt_at=None, error="")
        production = Production(self.db, self.settings, self.llm, self.google, run)
        if "prompts" not in production.state:
            production.keep(prompts=prompts.snapshot(self.db))
        try:
            await production.produce()
        except (SetupError, QuotaError) as e:
            self.stop_crew("waiting", str(e))
            production.keep(paused_at=now_iso())
            wait = e.wait_minutes if isinstance(e, QuotaError) else SETUP_WAIT_MINUTES
            self.db.update("runs", "id", run["id"], status="waiting", error=str(e), next_attempt_at=later(wait))
        except Exception as e:
            log.exception("Attempt %s of run %s failed", number, run["date"])
            self.stop_crew("failed", str(e))
            if number >= self.settings.max_attempts:
                return self.close(run, str(e))
            wait = RETRY_MINUTES[min(number, len(RETRY_MINUTES)) - 1]
            self.db.update("runs", "id", run["id"], status="retrying", error=str(e)[:500], next_attempt_at=later(wait))
        else:
            self.db.update("runs", "id", run["id"], status="done", finished_at=now_iso(), error="")
            self.clean_up()

    def signed_in_since(self, paused_at: str | None) -> bool:
        path = self.settings.google_token_path
        return bool(paused_at) and path.is_file() and path.stat().st_mtime > datetime.fromisoformat(paused_at).timestamp()

    def close(self, run: dict, reason: str) -> None:
        self.db.update("runs", "id", run["id"], status="failed", error=reason[:500], finished_at=now_iso(), next_attempt_at=None)
        self.db.run("UPDATE videos SET status = 'Not finished' WHERE run_id = ? AND status = 'Rendering'", run["id"])

    def stop_crew(self, status: str, reason: str) -> None:
        for member, info in self.db.get("crew", {}).items():
            if info["status"] == "working":
                self.db.crew(member, status, reason)
                self.db.event(member, reason, "warn" if status == "waiting" else "error")

    def clean_up(self) -> None:
        """Local copies of old, uploaded videos go; Drive and YouTube keep theirs."""
        oldest = (date.today() - timedelta(days=self.settings.keep_days)).isoformat()
        for run in self.db.all("SELECT id FROM runs WHERE status = 'done' AND date < ?", oldest):
            for row in self.db.all("SELECT spec FROM videos WHERE run_id = ?", run["id"]):
                shutil.rmtree(self.settings.root / "series" / json.loads(row["spec"])["series_id"], ignore_errors=True)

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
        except (SetupError, QuotaError) as e:
            job |= {"status": "waiting", "next": later(SETUP_WAIT_MINUTES)}
            self.stop_crew("waiting", str(e))
        except Exception as e:
            log.exception("Analytics failed")
            job |= {"status": "failed", "attempts": job["attempts"] + 1, "next": later(RETRY_MINUTES[0])}
            self.stop_crew("failed", str(e))
        self.db.set("analytics", {**job, "last": now_iso()})

    async def analyse(self) -> tuple[str, str]:
        rows = await asyncio.to_thread(self.google.sync_numbers, self.db)
        watched = [r for r in rows if r["Views"] > 0]
        if not watched:
            return "skipped", "No views to learn from yet"
        self.db.crew("analyst", "working", f"Studying {len(watched)} videos")
        table = "\n".join(
            f"- {r.get('Title', '')} | part {r.get('Part Number', '?')} of {r.get('Total Parts', '?')} | {str(r.get('Date', ''))[:10]} | "
            f"{r['Views']} views, {r['Likes']} likes, {r['Comments']} comments"
            + "".join(f", {r[k]} {label}" for k, label in WATCH_NUMBERS.items() if k in r)
            + f" | hook ({r.get('Hook Type') or 'type unknown'}): {r.get('Hook', '')} | emotion: {r.get('Emotion') or 'unknown'}"
            f" | sent to: {r.get('Share With') or 'unknown'} | topic: {r.get('Topic', '')}"
            for r in watched[-60:])
        lessons = await self.llm.ask(prompts.current(self.db, "analyst")[1], (
            f"Today is {datetime.now(self.settings.tz):%d %B %Y}. Numbers for each video, oldest first:\n{table}\n\n"
            "Give two to four short points for each list."
        ), Lessons, fast=True)
        self.db.set("lessons", "\n".join([
            *(f"Works: {x}" for x in lessons.what_works), *(f"Avoid: {x}" for x in lessons.what_to_avoid),
            f"Try next: {lessons.next_experiment}"]))
        return "done", f"Read {len(watched)} videos. Try next: {lessons.next_experiment}"
