"""A private upload is scheduled on YouTube and tracked in the studio."""
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app import view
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
