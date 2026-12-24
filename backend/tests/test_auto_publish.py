"""The studio fills future YouTube slots without a browser."""
import asyncio
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from app import auto_publish
from tests.test_studio import studio, tick  # noqa: F401


def enable(instance):
    instance.settings.youtube_auto_schedule = True
    instance.settings.analytics_time = "23:59:59.999999"
    instance.settings.google_token_path.write_text(json.dumps({"scopes": ["https://www.googleapis.com/auth/youtube.force-ssl"]}))


def test_publish_slots_skip_past_and_booked_times(studio):  # noqa: F811
    now = datetime(2026, 12, 24, 17, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert auto_publish.next_slot(studio.db, now).hour == 18
    for index, hour in enumerate((18, 21)):
        stamp = now.replace(hour=hour).astimezone(ZoneInfo("UTC")).isoformat()
        studio.db.run("INSERT INTO videos (part_key, status, youtube_publish_at) VALUES (?, 'Uploaded (Private)', ?)", str(index), stamp)
    tomorrow = auto_publish.next_slot(studio.db, now)
    assert tomorrow.date() == (now + timedelta(days=1)).date() and tomorrow.hour == 9


def test_background_run_uploads_once_and_recovers_an_interrupted_schedule(studio, monkeypatch):  # noqa: F811
    enable(studio)
    accepted = {}

    def schedule(db, youtube_id, slot):
        assert studio.youtube.channel[youtube_id]["status"]["privacyStatus"] == "private"
        accepted[youtube_id] = slot
        raise ConnectionError("Response was lost after YouTube accepted the schedule")

    def recover(db, youtube_id, requested):
        assert requested == accepted[youtube_id]
        db.update("videos", "youtube_id", youtube_id, youtube_publish_at=requested.isoformat())
        return True

    monkeypatch.setattr(studio.youtube, "schedule_publish", schedule)
    monkeypatch.setattr(studio.youtube, "recover_schedule", recover)
    run = tick(studio)
    assert run["kind"] == "automatic" and run["status"] == "retrying"
    assert len(studio.youtube.channel) == 1
    assert studio.db.one("SELECT youtube_publish_at FROM videos")["youtube_publish_at"] == ""

    studio.db.update("runs", "id", run["id"], next_attempt_at=None)

    async def stop_after_retry():
        pass

    monkeypatch.setattr(studio, "fill_calendar", stop_after_retry)
    assert tick(studio)["status"] == "done"
    assert studio.db.one("SELECT youtube_publish_at FROM videos")["youtube_publish_at"]
    assert len(studio.youtube.channel) == 1
    assert studio.db.one("SELECT COUNT(*) AS count FROM runs WHERE kind = 'daily'")["count"] == 0


def test_another_reel_starts_while_tomorrows_slots_are_open(studio, monkeypatch):  # noqa: F811
    enable(studio)
    now = datetime.now(studio.settings.tz)
    busy = [now.replace(hour=hour, minute=0, second=0, microsecond=0) for hour in (9, 18, 21)]
    for index, slot in enumerate(busy):
        studio.db.run("INSERT INTO videos (part_key, status, youtube_publish_at) VALUES (?, 'Uploaded (Private)', ?)", str(index), slot.isoformat())
    requested = []

    async def attempt(run):
        assert len(requested) == studio.db.one("SELECT COUNT(*) AS n FROM runs WHERE status = 'done'")["n"]
        requested.append(auto_publish.next_slot(studio.db, datetime.now(studio.settings.tz)))
        studio.db.update("runs", "id", run["id"], status="done", finished_at=now.isoformat())
        studio.db.run("INSERT INTO videos (part_key, status, youtube_publish_at) VALUES (?, 'Uploaded (Private)', ?)", f"new-{run['id']}", requested[-1].isoformat())

    monkeypatch.setattr(studio, "attempt", attempt)
    for _ in range(3):
        asyncio.run(studio.tick())
    assert [slot.hour for slot in requested] == [9, 18, 21]
    assert {slot.date() for slot in requested} == {(now + timedelta(days=1)).date()}


def test_rejects_a_duplicate_video_file(studio, tmp_path):  # noqa: F811
    for key in ("old", "new"):
        path = tmp_path / f"{key}.mp4"
        path.write_bytes(b"same rendered video")
        studio.db.run("INSERT INTO videos (part_key, result) VALUES (?, ?)", key, json.dumps({"video_path": str(path)}))
    with pytest.raises(auto_publish.DuplicateReel, match="same rendered video"):
        auto_publish.verify_unique_file(studio.db, "new")


def test_switching_on_automation_adopts_the_in_progress_reel(studio, monkeypatch):  # noqa: F811
    studio.make_now()
    old = studio.db.one("SELECT id, state FROM runs")
    enable(studio)
    called = []

    async def attempt(run):
        called.append(run)

    monkeypatch.setattr(studio, "attempt", attempt)
    asyncio.run(studio.tick())
    assert [(run["id"], run["kind"], run["state"]) for run in called] == [(old["id"], "automatic", old["state"])]
    assert studio.db.one("SELECT COUNT(*) AS n FROM runs")["n"] == 1


def test_full_queue_waits_for_youtube_then_creates_only_one_replacement(studio, monkeypatch):  # noqa: F811
    enable(studio)
    studio.calendar_ready = True
    now = datetime.now(studio.settings.tz)
    for index in range(6):
        when = now + timedelta(hours=index - 1)
        studio.db.run(
            "INSERT INTO videos (part_key, status, youtube_id, youtube_publish_at) VALUES (?, 'Uploaded (Private)', ?, ?)",
            f"reel-{index}", f"yt{index}", when.isoformat(),
        )
    confirmed = False
    started = []

    def refresh_due(db):
        if confirmed:
            db.update("videos", "youtube_id", "yt0", status="Uploaded (Public)", youtube_publish_at="")

    async def attempt(run):
        started.append(run["id"])
        studio.db.update("runs", "id", run["id"], status="done", finished_at=now.isoformat())
        studio.db.run(
            "INSERT INTO videos (part_key, status, youtube_id, youtube_publish_at) VALUES (?, 'Uploaded (Private)', ?, ?)",
            "replacement", "new-yt", auto_publish.next_slot(studio.db, now).isoformat(),
        )

    monkeypatch.setattr(studio.youtube, "refresh_due_publications", refresh_due)
    monkeypatch.setattr(studio, "attempt", attempt)
    asyncio.run(studio.tick())
    assert started == []

    confirmed = True
    studio.publication_check_at = None
    asyncio.run(studio.tick())
    asyncio.run(studio.tick())
    assert len(started) == 1
    assert studio.db.one("SELECT COUNT(*) AS total FROM videos WHERE youtube_publish_at != ''")["total"] == 6
