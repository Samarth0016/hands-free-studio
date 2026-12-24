"""Tests for app-side scheduled posts (time windows, AI-created scheduled reels, manual uploads, retries)."""
import asyncio
import json
import os
import tempfile
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="studio-test-"))

from app import library, main, scheduler, scheduling, view
from app.config import Settings
from app.db import DB
from app.errors import QuotaError
from tests.test_studio import FakeAgents, FakeYouTube, studio, tick  # noqa: F401


def test_resolve_window_picks_inside_range_and_handles_rollover():
    tz = ZoneInfo("Asia/Kolkata")
    now = datetime(2026, 12, 24, 10, 0, 0, tzinfo=tz)

    win = scheduling.resolve_window("11:00", "11:30", "2026-12-24", "public", tz, now=now)
    assert win["start"] == "2026-12-24T11:00:00+05:30"
    assert win["end"] == "2026-12-24T11:30:00+05:30"
    assert win["start"] <= win["scheduled_at"] <= win["end"]
    assert win["visibility"] == "public"

    # When current time is inside the window, scheduled_at stays in [now, end]
    inside_now = datetime(2026, 12, 24, 11, 20, 0, tzinfo=tz)
    inside = scheduling.resolve_window("11:00", "11:30", "2026-12-24", "unlisted", tz, now=inside_now)
    assert inside_now.isoformat(timespec="seconds") <= inside["scheduled_at"] <= inside["end"]

    # When date is omitted and window already ended today, roll over to tomorrow
    late_now = datetime(2026, 12, 24, 14, 0, 0, tzinfo=tz)
    tomorrow = scheduling.resolve_window("11:00", "11:30", None, "private", tz, now=late_now)
    assert tomorrow["start"] == "2026-12-25T11:00:00+05:30"
    assert tomorrow["end"] == "2026-12-25T11:30:00+05:30"

    with pytest.raises(ValueError, match="already passed"):
        scheduling.resolve_window("11:00", "11:30", "2026-12-24", "public", tz, now=late_now)

    with pytest.raises(ValueError, match="after start time"):
        scheduling.resolve_window("12:00", "11:30", "2026-12-24", "public", tz, now=now)


def test_ai_reel_scheduled_in_app_holds_until_window_then_posts(studio):  # noqa: F811
    studio.settings.production_time = "23:59:59.999999"
    future_date = (datetime.now(studio.settings.tz) + timedelta(days=1)).date().isoformat()

    studio.make_now({"start_time": "11:00", "end_time": "11:30", "date": future_date, "visibility": "public"})
    run = tick(studio)
    assert run["status"] == "done"

    # Not uploaded to YouTube yet; held locally as Scheduled in our app
    assert len(studio.youtube.channel) == 0
    page = view.state(studio.db, studio.settings)
    assert page["reels"] == []
    assert len(page["scheduled"]) == 1
    sched = page["scheduled"][0]
    assert sched["visibility"] == "public"
    assert sched["video"] == f"/api/media/{sched['id']}.mp4"

    # Ticking before the scheduled time keeps it scheduled without uploading
    asyncio.run(studio.tick())
    assert len(studio.youtube.channel) == 0

    # Once the scheduled time arrives, the app posts it automatically
    past = (datetime.now(studio.settings.tz) - timedelta(seconds=5)).isoformat(timespec="seconds")
    studio.db.update("videos", "part_key", sched["id"], scheduled_at=past)
    asyncio.run(studio.tick())

    assert len(studio.youtube.channel) == 1
    assert studio.youtube.channel["y0"]["status"]["privacyStatus"] == "public"
    after = view.state(studio.db, studio.settings)
    assert after["scheduled"] == []
    assert len(after["reels"]) == 1
    assert after["reels"][0]["youtube_id"] == "y0"


@pytest.mark.parametrize("days_later", [0, 1])
def test_reel_finishing_after_its_posting_window_stays_local(studio, days_later):  # noqa: F811
    studio.settings.production_time = "23:59:59.999999"
    studio.make_now()
    run = studio.db.one("SELECT id FROM runs")
    started = datetime.now(studio.settings.tz) - timedelta(days=days_later)
    past = (started - timedelta(minutes=10)).isoformat(timespec="seconds")
    schedule = {"start": past, "end": past, "scheduled_at": past, "visibility": "public"}
    studio.db.update("runs", "id", run["id"], date=started.date().isoformat(), state=json.dumps({"schedule": schedule}))

    assert tick(studio)["status"] == "done"
    page = view.state(studio.db, studio.settings)
    assert page["run"]["schedule_missed"] is True
    assert page["scheduled"] == []
    assert len(page["reels"]) == 1
    assert page["reels"][0]["video"]
    assert page["reels"][0]["can_schedule"] is True
    assert studio.youtube.channel == {}


def test_scheduled_post_retries_instagram_without_double_uploading_youtube(studio, monkeypatch):  # noqa: F811
    studio.settings.production_time = "23:59:59.999999"
    studio.settings.instagram_access_token = "IGAAtest"
    studio.settings.instagram_account_id = "999"

    video = studio.settings.root / "scheduled" / "SCHED-1" / "video.mp4"
    poster = studio.settings.root / "scheduled" / "SCHED-1" / "poster.jpg"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"mp4")
    poster.write_bytes(b"jpg")
    spec = scheduling.build_manual_spec("SCHED-1", "My scheduled video", "Desc", "#Facts")
    past = (datetime.now(studio.settings.tz) - timedelta(minutes=1)).isoformat(timespec="seconds")
    studio.db.run(
        "INSERT INTO videos (part_key, run_id, spec, status, result, created_at, schedule_start, schedule_end, scheduled_at, schedule_visibility) "
        "VALUES (?, NULL, ?, 'Scheduled', ?, '2026-12-24T10:00:00Z', ?, ?, ?, 'public')",
        spec.part_key,
        spec.model_dump_json(),
        scheduling.rendered_record(video, poster, 12.5),
        past,
        past,
        past,
    )

    # Manual uploads should not pollute AI Scout used_topics
    assert library.used_topics(studio.db) == "None yet"

    ig_calls = 0

    def flaky_ig(db, item_spec):
        nonlocal ig_calls
        ig_calls += 1
        if ig_calls == 1:
            raise QuotaError("Instagram busy", wait_minutes=5)
        db.update("videos", "part_key", item_spec.part_key, instagram_id="ig_99", instagram_url="https://instagram.com/reel/ig_99/")

    monkeypatch.setattr(studio.instagram, "upload", flaky_ig)

    asyncio.run(studio.tick())
    row = studio.db.one("SELECT * FROM videos WHERE part_key = ?", "SCHED-1")
    assert row["status"] == "Scheduled"
    assert row["youtube_id"] == "y0"
    assert "Instagram busy" in row["schedule_error"]

    # Next tick after pause retries Instagram only and completes without duplicate YouTube upload
    studio.db.update("videos", "part_key", "SCHED-1", schedule_next_at="")
    asyncio.run(studio.tick())
    done = studio.db.one("SELECT * FROM videos WHERE part_key = ?", "SCHED-1")
    assert done["youtube_id"] == "y0"
    assert done["instagram_id"] == "ig_99"
    assert done["status"] == "Uploaded (Public)"
    assert len(studio.youtube.channel) == 1


def test_http_upload_edit_post_now_and_cancel_endpoints(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path,
        production_time="23:59:59.999999",
        analytics_time="23:59:59.999999",
        gemini_api_key="x",
        google_client_id="x",
        google_client_secret="x",
    )
    settings.google_token_path.write_text("{}")
    db = DB(tmp_path / "api.db")
    sched = scheduler.Scheduler(db, settings)
    sched.agents, sched.youtube = FakeAgents(), FakeYouTube(settings)

    monkeypatch.setattr(main, "settings", settings)
    monkeypatch.setattr(main, "db", db)
    monkeypatch.setattr(main, "scheduler", sched)
    monkeypatch.setattr(scheduling, "inspect_and_poster", lambda v, p, _t: (p.write_bytes(b"jpg"), 15.0)[1])

    client = TestClient(main.app)
    future_date = (datetime.now(settings.tz) + timedelta(days=1)).date().isoformat()
    resp = client.post(
        f"/api/scheduled/upload?title=My+Clip&start_time=11:00&end_time=11:30&date={future_date}&visibility=public",
        content=b"fake-mp4-bytes",
    )
    assert resp.status_code == 201
    created = resp.json()
    part_key = created["id"]
    assert created["title"] == "My Clip"
    assert created["manual"] is True

    # Reschedule to unlisted
    edit_resp = client.put(
        f"/api/videos/{part_key}/schedule",
        json={"start_time": "12:00", "end_time": "12:30", "date": future_date, "visibility": "unlisted"},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["visibility"] == "unlisted"

    # Unschedule -> moves to reels with can_schedule=True
    unsched = client.delete(f"/api/videos/{part_key}/schedule")
    assert unsched.status_code == 200
    state_json = client.get("/api/state").json()
    assert state_json["scheduled"] == []
    assert state_json["reels"][0]["can_schedule"] is True

    # Re-schedule as unlisted, then post now -> uploads immediately with that visibility
    resched = client.put(
        f"/api/videos/{part_key}/schedule",
        json={"start_time": "12:00", "end_time": "12:30", "date": future_date, "visibility": "unlisted"},
    )
    assert resched.status_code == 200
    post_resp = client.post(f"/api/videos/{part_key}/post")
    assert post_resp.status_code == 202
    asyncio.run(sched.tick())
    after = client.get("/api/state").json()
    assert after["reels"][0]["youtube_id"] == "y0"
    assert after["reels"][0]["visibility"] == "unlisted"

    # Cannot delete a video once it's on YouTube
    del_resp = client.delete(f"/api/videos/{part_key}")
    assert del_resp.status_code == 422

    # POST /api/runs accepts both a schedule window and an empty body
    sched_run = client.post(
        "/api/runs",
        json={"schedule": {"start_time": "11:00", "end_time": "11:30", "date": future_date, "visibility": "public"}},
    )
    assert sched_run.status_code == 202
    assert json.loads(db.one("SELECT state FROM runs ORDER BY id DESC LIMIT 1")["state"])["schedule"]["visibility"] == "public"

    db.run("DELETE FROM runs")
    plain_run = client.post("/api/runs")
    assert plain_run.status_code == 202


def test_demo_scheduled_post_completes_on_time(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, demo=True, data_dir=tmp_path, production_time="23:59:59.999999")
    s = scheduler.Scheduler(DB(tmp_path / "d.db"), settings)
    video = settings.root / "scheduled" / "SCHED-demo" / "video.mp4"
    poster = settings.root / "scheduled" / "SCHED-demo" / "poster.jpg"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"mp4")
    poster.write_bytes(b"jpg")
    spec = scheduling.build_manual_spec("SCHED-demo", "Demo post")
    past = (datetime.now(settings.tz) - timedelta(seconds=5)).isoformat(timespec="seconds")
    s.db.run(
        "INSERT INTO videos (part_key, run_id, spec, status, result, created_at, schedule_start, schedule_end, scheduled_at, schedule_visibility) "
        "VALUES (?, NULL, ?, 'Scheduled', ?, '2026-12-24T10:00:00Z', ?, ?, ?, 'public')",
        spec.part_key,
        spec.model_dump_json(),
        scheduling.rendered_record(video, poster, 10.0),
        past,
        past,
        past,
    )
    asyncio.run(s.tick())
    row = s.db.one("SELECT * FROM videos WHERE part_key = ?", "SCHED-demo")
    assert row["status"] == "Demo, not uploaded"
