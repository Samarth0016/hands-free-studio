"""A private upload is scheduled on YouTube and tracked in the studio."""
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from app import view
from app.errors import QuotaError
from fastapi.testclient import TestClient
from tests.test_studio import studio  # noqa: F401


def test_schedules_a_private_video_and_syncs_its_publication(studio, monkeypatch):  # noqa: F811
    monkeypatch.setenv("DATA_DIR", str(studio.settings.data_dir))
    from app import main

    for name, value in (("db", studio.db), ("scheduler", studio), ("settings", studio.settings)):
        monkeypatch.setattr(main, name, value)
    studio.db.run("INSERT INTO videos (part_key, spec, status, youtube_id) VALUES (?, ?, ?, ?)",
                  "REEL-1", json.dumps({"title": "Private reel"}), "Uploaded (Private)", "yt1")
    current = {"privacyStatus": "private", "embeddable": True, "license": "creativeCommon", "uploadStatus": "processed"}
    sent = []

    def list_video(**query):
        assert query == {"part": "status", "id": "yt1"}
        return SimpleNamespace(execute=lambda: {"items": [{"status": current}]})

    def update_video(**query):
        sent.append(query)
        return SimpleNamespace(execute=lambda: {"status": query["body"]["status"]})

    videos = SimpleNamespace(list=list_video, update=update_video)
    monkeypatch.setattr(studio.youtube, "_service", lambda *_: SimpleNamespace(videos=lambda: videos))
    client = TestClient(main.app)
    path = "/api/videos/REEL-1/youtube-schedule"
    tomorrow = (datetime.now(studio.settings.tz) + timedelta(days=1)).replace(second=0, microsecond=0)
    local_time = tomorrow.replace(tzinfo=None).isoformat(timespec="minutes")
    expected = tomorrow.astimezone(UTC).isoformat().replace("+00:00", "Z")

    assert client.put(path, json={"publish_at": "2020-01-01T10:00"}).status_code == 422
    assert sent == []
    answer = client.put(path, json={"publish_at": local_time})
    assert answer.status_code == 200
    assert answer.json() == {"publish_at": expected}
    assert sent == [{"part": "status", "body": {"id": "yt1", "status": {
        "privacyStatus": "private", "publishAt": expected, "embeddable": True, "license": "creativeCommon",
    }}}]
    assert view.state(studio.db, studio.settings)["reels"][0]["youtube_publish_at"] == expected

    current["privacyStatus"] = "public"
    assert client.put(path, json={"publish_at": local_time}).status_code == 422
    assert len(sent) == 1
    studio.youtube._save_numbers(studio.db, {"id": "yt1", "snippet": {"title": "Public reel"}, "status": current})
    reel = view.state(studio.db, studio.settings)["reels"][0]
    assert reel["visibility"] == "public"
    assert reel["youtube_publish_at"] == ""


def test_youtube_schedule_limit_does_not_allow_a_seventh_video(studio, monkeypatch):  # noqa: F811
    studio.settings.youtube_auto_schedule = True
    publish_at = datetime.now(UTC) + timedelta(hours=2)
    for index in range(6):
        studio.db.run(
            "INSERT INTO videos (part_key, status, youtube_id, youtube_publish_at) VALUES (?, 'Uploaded (Private)', ?, ?)",
            f"reel-{index}", f"yt{index}", publish_at.isoformat(),
        )

    def no_api_call(*_):
        pytest.fail("A full queue must not call YouTube")

    monkeypatch.setattr(studio.youtube, "_service", no_api_call)
    with pytest.raises(QuotaError, match="Six videos"):
        studio.youtube.schedule_publish(studio.db, "new-yt", publish_at + timedelta(hours=1))


def test_due_publication_refresh_keeps_a_video_until_youtube_makes_it_public(studio, monkeypatch):  # noqa: F811
    scheduled = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    studio.db.run(
        "INSERT INTO videos (part_key, status, youtube_id, youtube_publish_at) VALUES (?, 'Uploaded (Private)', ?, ?)",
        "due-video", "yt1", scheduled,
    )
    status = {"privacyStatus": "private", "publishAt": scheduled}

    def list_status(**query):
        assert query == {"part": "status", "id": "yt1"}
        return SimpleNamespace(execute=lambda: {"items": [{"id": "yt1", "status": status}]})

    videos = SimpleNamespace(list=list_status)
    monkeypatch.setattr(studio.youtube, "_service", lambda *_: SimpleNamespace(videos=lambda: videos))
    studio.youtube.refresh_due_publications(studio.db)
    assert studio.db.one("SELECT youtube_publish_at FROM videos")["youtube_publish_at"] == scheduled

    status["privacyStatus"] = "public"
    studio.youtube.refresh_due_publications(studio.db)
    assert studio.db.one("SELECT status, youtube_publish_at FROM videos") == {"status": "Uploaded (Public)", "youtube_publish_at": ""}


def test_upload_resumes_the_existing_request_after_a_broken_pipe(studio, tmp_path, monkeypatch):  # noqa: F811
    from app import youtube
    from tests.test_instagram import make_reel

    source = tmp_path / "reel.mp4"
    source.write_bytes(b"video data")
    waits = []
    monkeypatch.setattr(youtube.time, "sleep", waits.append)
    chunks = iter([BrokenPipeError("socket closed"), ConnectionResetError("socket reset"), (None, {"id": "yt1"})])
    uploads = []

    def next_chunk(**_):
        result = next(chunks)
        if isinstance(result, Exception):
            raise result
        return result

    def insert(**_):
        uploads.append(1)
        return SimpleNamespace(next_chunk=next_chunk)

    service = SimpleNamespace(videos=lambda: SimpleNamespace(insert=insert))
    assert studio.youtube._insert(service, make_reel(), str(source), "private") == "yt1"
    assert uploads == [1]
    assert waits == [2, 4]
