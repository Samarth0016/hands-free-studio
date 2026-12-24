"""Tests for Instagram Reels uploading, retries, error mapping, and pipeline integration."""
import asyncio
import json

import httpx
import pytest

from app import example, instagram, scheduler, swarm, view
from app.config import Settings
from app.db import DB
from app.errors import QuotaError, SetupError
from app.instagram import CAPTION_LIMIT, Instagram, build_caption
from app.media.stage import Check, Still
from app.media.voice import Narration
from app.schemas import Reel, Rendered
from tests.test_studio import FakeAgents, FakeYouTube


def make_reel(part_key: str = "REEL-1") -> Reel:
    return Reel(
        part_key=part_key,
        series_title="Railway Stones",
        title="Railway track par patthar kyun?",
        hook="Kabhi socha hai?",
        hook_type="question",
        topic="Why do railway tracks have stones?",
        core_message="They hold the track in place.",
        surprise="A train weighs hundreds of tons.",
        share_with="Train lovers",
        words="Kabhi socha hai?",
        sources=["Track ballast"],
        description="Asli scientific reason.",
        hashtags="#Shorts #Railway #Science",
        filename="reel.mp4",
    )


def seed_rendered_video(db: DB, tmp_path, part_key: str = "REEL-1") -> Reel:
    video = tmp_path / "reel.mp4"
    poster = tmp_path / "reel.jpg"
    video.write_bytes(b"mp4-binary-payload")
    poster.write_bytes(b"jpg")
    spec = make_reel(part_key)
    rendered = Rendered(video_path=str(video), poster_path=str(poster), duration=30.0, speaker="Charon")
    db.run(
        "INSERT INTO videos (part_key, run_id, spec, status, result, created_at) VALUES (?, 1, ?, 'Rendered', ?, '2026-12-24T09:00:00+00:00')",
        spec.part_key,
        spec.model_dump_json(),
        rendered.model_dump_json(),
    )
    return spec


def test_build_caption_converts_shorts_tag_and_caps_length():
    spec = make_reel()
    caption = build_caption(spec)
    assert "#Reels" in caption and "#Shorts" not in caption
    assert spec.title in caption and "#Railway" in caption

    long_spec = spec.model_copy(update={"description": "A" * 3000})
    capped = build_caption(long_spec)
    assert len(capped) <= CAPTION_LIMIT
    assert capped.startswith(spec.title) and "#Reels" in capped and capped.endswith("#Science")


def test_host_auto_selection():
    fb = Instagram(Settings(_env_file=None, instagram_access_token="EAAtoken", instagram_account_id="123"))
    ig = Instagram(Settings(_env_file=None, instagram_access_token="IGAAtoken", instagram_account_id="123"))
    custom = Instagram(Settings(_env_file=None, instagram_access_token="IGAAtoken", instagram_account_id="123", instagram_graph_host="custom.example"))
    assert fb.graph_base == "https://graph.facebook.com/v21.0"
    assert ig.graph_base == "https://graph.instagram.com/v21.0"
    assert custom.graph_base == "https://custom.example/v21.0"


def test_full_resumable_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(instagram, "POLL_INTERVAL", 0)
    db = DB(tmp_path / "ig.db")
    spec = seed_rendered_video(db, tmp_path)
    settings = Settings(_env_file=None, data_dir=tmp_path, instagram_access_token="EAAtest", instagram_account_id="17841400")
    calls = []
    poll_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        calls.append((request.method, str(request.url)))
        if request.url.path == "/v21.0/17841400/media" and request.method == "POST":
            return httpx.Response(200, json={"id": "cont_1", "uri": "https://rupload.facebook.com/ig-api-upload/v21.0/cont_1"})
        if request.url.host == "rupload.facebook.com":
            assert request.headers["Authorization"] == "OAuth EAAtest"
            assert request.headers["offset"] == "0"
            assert request.read() == b"mp4-binary-payload"
            return httpx.Response(200, json={"success": True})
        if request.url.path == "/v21.0/cont_1" and request.method == "GET":
            poll_count += 1
            return httpx.Response(200, json={"status_code": "IN_PROGRESS" if poll_count == 1 else "FINISHED"})
        if request.url.path == "/v21.0/17841400/media_publish" and request.method == "POST":
            return httpx.Response(200, json={"id": "ig_media_99"})
        if request.url.path == "/v21.0/ig_media_99" and request.method == "GET":
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/reel/Cx123/"})
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    ig = Instagram(settings)
    monkeypatch.setattr(ig, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))

    ig.upload(db, spec)
    row = db.one("SELECT * FROM videos WHERE part_key = ?", spec.part_key)
    assert row["instagram_container_id"] == "cont_1"
    assert row["instagram_id"] == "ig_media_99"
    assert row["instagram_url"] == "https://www.instagram.com/reel/Cx123/"
    assert poll_count == 2

    # Second call is a no-op because instagram_id is already saved
    before = len(calls)
    ig.upload(db, spec)
    assert len(calls) == before


def test_retry_reuses_finished_container(tmp_path, monkeypatch):
    monkeypatch.setattr(instagram, "POLL_INTERVAL", 0)
    db = DB(tmp_path / "ig.db")
    spec = seed_rendered_video(db, tmp_path)
    db.update("videos", "part_key", spec.part_key, instagram_container_id="cont_saved")
    settings = Settings(_env_file=None, data_dir=tmp_path, instagram_access_token="EAAtest", instagram_account_id="17841400")
    seen_paths = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.path)
        if request.url.path == "/v21.0/cont_saved":
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if request.url.path == "/v21.0/17841400/media_publish":
            return httpx.Response(200, json={"id": "ig_media_100"})
        if request.url.path == "/v21.0/ig_media_100":
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/reel/Reuse/"})
        raise AssertionError(f"Unexpected request: {request.url}")

    ig = Instagram(settings)
    monkeypatch.setattr(ig, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    ig.upload(db, spec)

    assert "/v21.0/17841400/media" not in seen_paths
    row = db.one("SELECT * FROM videos WHERE part_key = ?", spec.part_key)
    assert row["instagram_id"] == "ig_media_100"


def test_error_mapping_to_setup_and_quota(tmp_path, monkeypatch):
    db = DB(tmp_path / "ig.db")
    spec = seed_rendered_video(db, tmp_path)
    settings = Settings(_env_file=None, data_dir=tmp_path, instagram_access_token="EAAbad", instagram_account_id="17841400")
    ig = Instagram(settings)

    def auth_fail(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "Session has expired", "code": 190}})

    monkeypatch.setattr(ig, "_client", lambda: httpx.Client(transport=httpx.MockTransport(auth_fail)))
    with pytest.raises(SetupError, match="expired"):
        ig.upload(db, spec)

    def quota_fail(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Application request limit reached", "code": 4}})

    monkeypatch.setattr(ig, "_client", lambda: httpx.Client(transport=httpx.MockTransport(quota_fail)))
    with pytest.raises(QuotaError, match="limit"):
        ig.upload(db, spec)


def test_missing_flags_partial_instagram_config(tmp_path):
    base = Settings(_env_file=None, data_dir=tmp_path, gemini_api_key="x", google_client_id="x", google_client_secret="x")
    base.google_token_path.write_text("{}")
    assert view.missing(base) == []

    partial = base.model_copy(update={"instagram_access_token": "tok"})
    assert [m["label"] for m in view.missing(partial)] == ["Instagram setup"]

    complete = base.model_copy(update={"instagram_access_token": "tok", "instagram_account_id": "123"})
    assert view.missing(complete) == []


def test_scheduler_uploads_to_youtube_and_instagram(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path,
        production_time="00:00",
        analytics_time="00:00",
        gemini_api_key="x",
        google_client_id="x",
        google_client_secret="x",
        instagram_access_token="IGAAtest",
        instagram_account_id="999",
    )
    settings.google_token_path.write_text("{}")
    s = scheduler.Scheduler(DB(tmp_path / "s.db"), settings)
    s.agents, s.youtube = FakeAgents(), FakeYouTube(settings)

    def film(timeline, scenes, folder, _settings, progress):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "film_0_0.mp4").write_bytes(b"x")
        return [folder / "film_0_0.mp4"]

    def finish(timeline, clips, sounds, voice, mood, folder, video, poster, _settings):
        video.write_bytes(b"x")
        poster.write_bytes(b"x")
        return timeline["duration"]

    def check(timeline, scenes, beats):
        return {b: Check(b, error="", stills=[Still(0.5, b"x", [], 0.4)], sounds=[{"name": "thud", "at": 0}]) for b in beats}

    monkeypatch.setattr(swarm.voice, "narrate", lambda *_: Narration(example.VOICE, example.SECONDS, example.WORDS, "Charon"))
    monkeypatch.setattr(swarm.stage, "check", check)
    monkeypatch.setattr(swarm.stage, "film", film)
    monkeypatch.setattr(swarm.reel, "finish", finish)
    monkeypatch.setattr(swarm.sources, "look_up", lambda *_: [])

    ig_uploads = []

    def fake_ig_upload(db, spec):
        ig_uploads.append(spec.part_key)
        db.update("videos", "part_key", spec.part_key, instagram_id="ig_1", instagram_url="https://www.instagram.com/reel/ig_1/")

    monkeypatch.setattr(s.instagram, "upload", fake_ig_upload)

    asyncio.run(s.tick())
    assert len(ig_uploads) == 1
    page = view.state(s.db, settings)
    assert page["instagram_enabled"] is True
    assert page["reels"][0]["youtube_id"] == "y0"
    assert page["reels"][0]["instagram_id"] == "ig_1"
    assert page["reels"][0]["instagram_url"] == "https://www.instagram.com/reel/ig_1/"
