"""Old posting windows become local reels when the app upgrades."""
import json
import os
import tempfile
from datetime import datetime

from fastapi.testclient import TestClient

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="studio-test-"))

from app import main, view
from app.db import DB, now_iso
from tests.test_studio import studio, tick  # noqa: F401


def test_retired_posts_remain_local_and_pending_runs_finish_without_posting(studio):  # noqa: F811
    studio.settings.production_time = "23:59:59.999999"
    studio.make_now()
    run = studio.db.one("SELECT id FROM runs")
    studio.db.update("runs", "id", run["id"], state=json.dumps({"schedule": {"visibility": "public"}}))
    clip = studio.settings.root / "clip.mp4"
    clip.write_bytes(b"mp4")
    studio.db.run(
        "INSERT INTO videos (part_key, spec, status, result, created_at) VALUES (?, ?, 'Scheduled', ?, ?)",
        "local-clip", json.dumps({"title": "Already rendered", "manual": True}),
        json.dumps({"video_path": str(clip)}), now_iso(),
    )
    studio.db.run("PRAGMA user_version = 1")
    studio.db = DB(studio.settings.root / "t.db")

    assert tick(studio)["status"] == "done"
    assert studio.youtube.channel == {}
    page = view.state(studio.db, studio.settings)
    assert page["run"]["saved_locally"] is True
    assert len(page["reels"]) == 2
    assert next(reel["video"] for reel in page["reels"] if reel["id"] == "local-clip") == "/api/media/local-clip.mp4"


def test_stale_scheduled_request_does_not_start_an_immediate_run(studio, monkeypatch):  # noqa: F811
    monkeypatch.setattr(main, "scheduler", studio)
    client = TestClient(main.app)
    assert client.post("/api/runs", json={"schedule": {"visibility": "public"}}).status_code == 422
    assert studio.db.one("SELECT id FROM runs") is None
    assert client.post("/api/scheduled/upload").status_code == 404
    assert client.post("/api/runs").status_code == 202
    run = studio.db.one("SELECT date, kind FROM runs")
    assert run == {"date": datetime.now(studio.settings.tz).date().isoformat(), "kind": "button"}
