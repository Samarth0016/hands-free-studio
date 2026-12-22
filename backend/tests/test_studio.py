"""The studio against stand-ins for the AI models, the renderer and YouTube."""
import asyncio
import json
import sqlite3
from datetime import datetime, timedelta

import pytest
from app import library, prompts, scheduler, swarm, view
from app.agents import BadOutput
from app.config import Settings
from app.db import DB
from app.demo import fake_answer
from app.errors import QuotaError, SetupError
from app.schemas import RenderResult, Review, Scouting, ShotList, Story, Verdict
from app.youtube import YouTube


class FakeCall:
    def __init__(self, answer):
        self.answer = answer

    def execute(self):
        return self.answer() if callable(self.answer) else self.answer

    def next_chunk(self, num_retries=0):
        return None, self.execute()


class FakeYouTube(YouTube):
    """The real class with an in-memory channel underneath."""

    def __init__(self, settings):
        super().__init__(settings)
        self.channel, self.fail_insert = {}, None

    def _service(self, name, version):
        fake = self

        class Tube:
            def videos(self): return self
            def channels(self): return self
            def playlistItems(self): return self

            def insert(self, body, **_):
                def go():
                    new = f"y{len(fake.channel)}"
                    fake.channel[new] = body
                    if fake.fail_insert:
                        error, fake.fail_insert = fake.fail_insert, None
                        raise error
                    return {"id": new}
                return FakeCall(go)

            def reports(self): return self

            def query(self, metrics, filters, **_):
                assert metrics == "views,averageViewPercentage,shares,subscribersGained"
                return FakeCall({"rows": [[i, 120, 71.5, 6, 2] for i in filters.removeprefix("video==").split(",")]})

            def list(self, part, id=None, **_):
                if part == "contentDetails":
                    return FakeCall({"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "U"}}}]})
                if part == "snippet":
                    return FakeCall({"items": [
                        {"snippet": {"title": b["snippet"]["title"], "resourceId": {"videoId": i}}} for i, b in fake.channel.items()]})
                return FakeCall({"items": [{"id": i, "statistics": {"viewCount": "120", "likeCount": "9"}} for i in id.split(",")]})
        return Tube()


class FakeAgents:
    def __init__(self):
        self.calls, self.fail = [], {}

    async def ask(self, system, task, shape, check=None, fast=False):
        self.calls.append((shape, system))
        self.last_task = task
        if shape in self.fail:
            raise self.fail.pop(shape)
        answer = fake_answer(shape, task)
        if check:
            check(answer)
        return answer


@pytest.fixture
def studio(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None, data_dir=tmp_path, production_time="00:00", analytics_time="00:00", openai_api_key="x", cloudflare_account_id="x",
        cloudflare_api_token="x", google_client_id="x", google_client_secret="x")
    settings.google_token_path.write_text("{}")
    rendered = []

    def render(part, folder, _settings, emit):
        rendered.append(part.part_key)
        folder.mkdir(parents=True, exist_ok=True)
        for name in (part.filename, part.filename.replace("mp4", "jpg")):
            (folder / name).write_bytes(b"x")
        emit("editor", "done", "Finished")
        return RenderResult(video_path=str(folder / part.filename), poster_path=str(folder / part.filename.replace("mp4", "jpg")),
                            duration=30, visual_source="flux-2")

    monkeypatch.setattr(swarm, "render_part", render)
    monkeypatch.setattr(swarm.trends, "headlines", lambda _: "1. Some headline")
    s = scheduler.Scheduler(DB(tmp_path / "t.db"), settings)
    s.agents, s.youtube, s.rendered = FakeAgents(), FakeYouTube(settings), rendered
    return s


def tick(studio):
    asyncio.run(studio.tick())
    return studio.db.one("SELECT * FROM runs ORDER BY id DESC LIMIT 1")


def skip_wait(studio):
    studio.db.run("UPDATE runs SET next_attempt_at = NULL")


def videos(studio):
    return studio.db.all("SELECT * FROM videos ORDER BY created_at, part_key")


def test_full_day(studio):
    run = tick(studio)
    assert run["status"] == "done" and run["attempt"] == 1
    assert [(r["youtube_id"], r["status"]) for r in videos(studio)] == [("y0", "Uploaded (Private)"), ("y1", "Uploaded (Private)")]
    assert {b["status"]["privacyStatus"] for b in studio.youtube.channel.values()} == {"private"}
    tick(studio)  # nothing happens twice on one day
    assert len(studio.rendered) == 2 and len(studio.youtube.channel) == 2


def test_numbers_reach_the_database_and_the_analyst(studio):
    tick(studio)
    studio.db.set("analytics", {})
    tick(studio)
    row = videos(studio)[0]
    assert [row[k] for k in ("views", "likes", "comments", "watched", "shares", "followers")] == [120, 9, 0, 71.5, 6, 2] and row["checked_at"]
    assert "120 views, 9 likes, 0 comments, 71.5 average percent watched, 6 shares" in studio.agents.last_task
    assert "hook (mid_crisis)" in studio.agents.last_task and "Try next" in studio.db.get("lessons")
    assert view.state(studio.db, studio.settings)["videos"][0]["views"] == 120


def test_the_scout_knows_the_earlier_videos(studio):
    assert library.used_topics(studio.db) == "None yet" and library.best_videos(studio.db) == "No numbers yet"
    tick(studio)
    studio.db.run("UPDATE videos SET views = 50 WHERE youtube_id = 'y1'")
    studio.make_now()
    background = json.loads(tick(studio)["state"])["background"]
    topic = json.loads(videos(studio)[0]["spec"])["topic"]
    assert background["used_topics"] == f"1. {topic}" and background["top_performers"].endswith(f"(50 views): {topic}")


def test_only_the_finished_videos_are_kept(studio):
    tick(studio)
    series = next((studio.settings.root / "series").iterdir())
    (series / "p1").mkdir()
    (series / "p1" / "line_0.wav").write_bytes(b"x")
    (series / "old.mp4.key").write_bytes(b"x")
    studio.clean_up(studio.db.one("SELECT * FROM runs"))
    assert sorted(p.suffix for p in series.iterdir()) == [".jpg", ".jpg", ".mp4", ".mp4"]


def test_the_button_makes_extra_videos(studio):
    tick(studio)
    studio.make_now()
    with pytest.raises(scheduler.CantStart, match="already"):
        studio.make_now()
    run = tick(studio)
    assert (run["kind"], run["status"]) == ("button", "done")
    assert len(studio.youtube.channel) == 4 and len(videos(studio)) == 4
    studio.make_now()
    assert tick(studio)["id"] == 3 and len(set(studio.rendered)) == 6


def test_the_button_does_not_replace_the_daily_video(studio):
    studio.settings.production_time = "23:59:59.999999"
    studio.make_now()
    assert tick(studio)["kind"] == "button"
    studio.settings.production_time = "00:00"
    assert tick(studio)["kind"] == "daily"


def test_the_button_tries_a_paused_run_again(studio):
    studio.agents.fail[Scouting] = QuotaError("Limit", 600)
    assert tick(studio)["status"] == "waiting"
    studio.make_now()
    assert tick(studio)["status"] == "done"
    assert len(studio.db.all("SELECT id FROM runs")) == 1


def test_the_button_explains_missing_setup(studio):
    studio.settings.openai_api_key = ""
    with pytest.raises(scheduler.CantStart, match="Set up Gemini or OpenAI first"):
        studio.make_now()


def test_a_database_from_the_first_version_still_works(tmp_path):
    con = sqlite3.connect(tmp_path / "old.db")
    con.executescript("""CREATE TABLE runs (id INTEGER PRIMARY KEY, date TEXT UNIQUE, status TEXT, attempt INTEGER DEFAULT 0, next_attempt_at TEXT,
        error TEXT DEFAULT '', state TEXT DEFAULT '{}', started_at TEXT, finished_at TEXT);
        INSERT INTO runs (id, date, status) VALUES (7, '2026-12-22', 'done');
        CREATE TABLE videos (part_key TEXT PRIMARY KEY, run_id INTEGER, spec TEXT, status TEXT, result TEXT DEFAULT '{}', drive_id TEXT DEFAULT '',
        drive_url TEXT DEFAULT '', youtube_id TEXT DEFAULT '', youtube_tried INTEGER DEFAULT 0, in_sheet INTEGER DEFAULT 0,
        views INTEGER DEFAULT 0, likes INTEGER DEFAULT 0, comments INTEGER DEFAULT 0, created_at TEXT);
        INSERT INTO videos (part_key, run_id, spec, drive_id, youtube_id, views) VALUES ('P1', 7, '{}', 'd', 'y', 5);""")
    con.close()
    for _ in range(2):
        db = DB(tmp_path / "old.db")
        assert [(r["id"], r["kind"], r["status"]) for r in db.all("SELECT * FROM runs")] == [(7, "daily", "done")]
        video = db.one("SELECT * FROM videos")
        assert (video["youtube_id"], video["views"], video["watched"]) == ("y", 5, None) and "drive_id" not in video
    db.run("INSERT INTO runs (date, status, kind) VALUES ('2026-12-22', 'running', 'button')")


def test_retry_resumes_and_gives_up_after_three(studio):
    studio.agents.fail[ShotList] = RuntimeError("boom")
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("retrying", 1) and "boom" in run["error"]
    assert tick(studio)["attempt"] == 1  # still waiting
    skip_wait(studio)
    assert tick(studio)["status"] == "done"
    assert [c[0] for c in studio.agents.calls].count(Scouting) == 1  # finished steps are not repeated


def test_gives_up_after_three_attempts(studio):
    for _ in range(3):
        studio.agents.fail[Scouting] = RuntimeError("down")
        run = tick(studio)
        skip_wait(studio)
    assert run["status"] == "failed" and run["attempt"] == 3
    assert tick(studio)["id"] == run["id"]


def test_setup_and_quota_pauses_use_no_attempt(studio):
    studio.agents.fail[Story] = SetupError("Out of credit")
    studio.settings.writer_count = 1
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("waiting", 1)
    studio.agents.fail[Review] = QuotaError("Limit", 60)
    skip_wait(studio)
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("waiting", 1)
    assert datetime.fromisoformat(run["next_attempt_at"]) > datetime.now().astimezone() + timedelta(minutes=55)
    skip_wait(studio)
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("done", 1)


def test_upload_that_was_cut_off_is_not_sent_twice(studio):
    studio.youtube.fail_insert = ConnectionError("lost")
    assert tick(studio)["status"] == "retrying"
    skip_wait(studio)
    assert tick(studio)["status"] == "done"
    assert len(studio.youtube.channel) == 2
    assert len(studio.rendered) == 2


def test_nothing_starts_without_setup(studio):
    studio.settings.openai_api_key = ""
    assert tick(studio) is None
    assert [i["key"] for i in view.state(studio.db, studio.settings)["setup"] if not i["ok"]] == ["scripts"]


def test_unsafe_drafts_are_never_made(studio):
    def reject(shape, task):
        answer = fake_answer(shape, task)
        if shape is Review:
            for v in answer.verdicts:
                v.safe_to_publish = False
        return answer
    original = studio.agents.ask

    async def ask(system, task, shape, check=None, fast=False):
        return reject(shape, task) if shape is Review else await original(system, task, shape, check, fast)
    studio.agents.ask = ask
    run = tick(studio)
    assert run["status"] == "retrying" and "rejected" in run["error"]
    assert "stories" not in json.loads(run["state"]) and not studio.rendered


def test_prompt_edits_wait_for_the_next_run(studio):
    studio.agents.fail[ShotList] = RuntimeError("boom")
    tick(studio)
    prompts.save(studio.db, "director", "New director prompt")
    skip_wait(studio)
    tick(studio)
    assert "New director prompt" not in {system for _, system in studio.agents.calls}
    studio.db.run("DELETE FROM runs")
    studio.db.run("DELETE FROM videos")
    tick(studio)
    assert "New director prompt" in {system for shape, system in studio.agents.calls if shape is ShotList}


def test_prompt_versions(studio):
    db = studio.db
    assert prompts.item(db, "writer")["version"] == 0
    prompts.save(db, "writer", "One")
    assert prompts.save(db, "writer", "One")["version"] == 1  # saving the same text adds no version
    after = prompts.reset(db, "writer")
    assert after["is_default"] and after["version"] == 2 and [h["version"] for h in after["history"]] == [2, 1]
    for bad in ("  ", "x" * 20_001):
        with pytest.raises(ValueError):
            prompts.save(db, "writer", bad)


def test_story_rules():
    good = fake_answer(Story, "Rewrite")
    swarm.check_story(good)
    for spoil in (
        lambda s: s.parts.pop(),
        lambda s: setattr(s.parts[0].dialogue[0], "line", "Only Latin"),
        lambda s: setattr(s.parts[0].dialogue[0], "speaker", "STRANGER"),
        lambda s: setattr(s.parts[0].dialogue[0], "line", "मेरे पास 20 रुपये हैं"),
        lambda s: setattr(s.parts[0].dialogue[0], "voice_role", "villain"),
        lambda s: [setattr(d, "voice_role", "hero") for p in s.parts for d in p.dialogue],
    ):
        story = good.model_copy(deep=True)
        spoil(story)
        with pytest.raises(BadOutput):
            swarm.check_story(story)


def test_one_weak_mark_pulls_the_score_down():
    marks = {"hook": 9, "payoff": 9, "progress": 9, "heart": 9, "hindi": 9, "sharing": 4}
    verdict = Verdict(story_index=0, **marks, safe_to_publish=True, strengths="", fixes=[])
    assert verdict.score == 6.9 and swarm.weakest(verdict) == "sharing"


def test_titles_fit_youtube():
    title = swarm.part_title("<b>" + "Lamba naam " * 20 + "(Part 1/2)", 2)
    assert len(title) <= 100 and title.endswith("(Part 2/2 Finale)") and "<" not in title
    assert swarm.hashtags(["#Shorts", "Hindi Story", "#"]) == "#Shorts #HindiStory"
