"""The studio against stand-ins for the AI models, the voice, the camera and YouTube."""
import asyncio
import json
import sqlite3
from datetime import datetime, timedelta

import httpx
import httpx2
import pytest
from app import collection, example, library, pace, prompts, scheduler, series, swarm, view
from app.agents import BadOutput
from app.config import Settings
from app.db import DB
from app.demo import fake_answer
from app.errors import QuotaError, SetupError
from app.media.stage import Check, Portrait, Still, used_in
from app.media.voice import Narration
from app.schemas import Built, Mistake, Review, Scene, Scenes, Scouting, Script, Theme, Thing, Verdict
from app.youtube import YouTube
from PIL import Image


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
        self.channel, self.fail_insert, self.custom_url = {}, None, "@sochakabhi3d"

    def _service(self, name, version):
        fake = self

        class Tube:
            def videos(self): return self
            def reports(self): return self
            def channels(self): return Channels()
            def playlistItems(self): return Uploads()

            def insert(self, body, **_):
                def go():
                    new = f"y{len(fake.channel)}"
                    fake.channel[new] = body
                    if fake.fail_insert:
                        error, fake.fail_insert = fake.fail_insert, None
                        raise error
                    return {"id": new}
                return FakeCall(go)

            def query(self, metrics, filters, **_):
                assert metrics == "views,averageViewPercentage,shares,subscribersGained"
                return FakeCall({"rows": [[i, 120, 71.5, 6, 2] for i in filters.removeprefix("video==").split(",")]})

            def list(self, part, id):
                return FakeCall({"items": [{
                    "id": i, "snippet": {**fake.channel[i]["snippet"], "thumbnails": {"high": {"url": f"{i}.jpg", "width": 480}, "default": {"url": "small.jpg", "width": 120}}},
                    "statistics": {"viewCount": "120", "likeCount": "9"}, "status": {"privacyStatus": "public"}} for i in id.split(",") if i in fake.channel]})

        class Channels:
            def list(self, part, mine):
                return FakeCall({"items": [{
                    "snippet": {"title": "SochaKabhi", "customUrl": fake.custom_url}, "contentDetails": {"relatedPlaylists": {"uploads": "U"}}}]})

        class Uploads:
            def list(self, part, playlistId, maxResults):
                return FakeCall({"items": [{"snippet": {
                    "title": b["snippet"]["title"], "publishedAt": "2026-12-20T10:00:00Z", "resourceId": {"videoId": i}}} for i, b in fake.channel.items()]})
        return Tube()


class FakeAgents:
    def __init__(self):
        self.calls, self.fail = [], {}

    async def ask(self, system, task, shape, check=None, fast=False):
        self.calls.append((shape, system, task))
        if shape in self.fail:
            raise self.fail.pop(shape)
        answer = fake_answer(shape, task)
        if check:
            check(answer)
        return answer


@pytest.fixture
def studio(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, data_dir=tmp_path, production_time="00:00", analytics_time="00:00", gemini_api_key="x",
                        google_client_id="x", google_client_secret="x")
    settings.google_token_path.write_text("{}")
    s = scheduler.Scheduler(DB(tmp_path / "t.db"), settings)
    s.agents, s.youtube, s.filmed, s.bad, s.offline, s.brought = FakeAgents(), FakeYouTube(settings), [], {}, False, set()

    def film(timeline, scenes, things, folder, _settings, progress):
        s.filmed.append((timeline, scenes, {t.id: t.code for t in things}))
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "film_0_0.mp4").write_bytes(b"x")
        progress([round((b["end"] - b["start"]) * 15) for b in timeline["beats"]])  # half of every scene
        s.page = view.state(s.db, settings)
        return [folder / "film_0_0.mp4"]

    def finish(timeline, clips, sounds, voice, mood, folder, video, poster, _settings):
        assert len(sounds) == len(timeline["beats"]) and mood == "curious"
        video.write_bytes(b"x")
        poster.write_bytes(b"x")
        return timeline["duration"]

    def check(timeline, scenes, beats, things):
        """s.bad says which codes don't run, those of the scenes and those of the things in them."""
        def error(code):
            return s.bad.get(code, "") or next((s.bad[t.code] for t in used_in(code, things) if t.code in s.bad), "")
        return {b: Check(b, error=error(scenes[b]), stills=[Still(0.5, b"x", [], 0.4)], sounds=[{"name": "thud", "at": 0}],
                         used={t.id: {"height": 3, "tint": "red"} for t in used_in(scenes[b], things)}) for b in beats}

    def offer(db, settings, words, offline=False):
        if offline:
            return []
        if s.offline:
            raise httpx.ConnectError("no internet")
        s.searched = words
        folder = collection.folder(settings)
        folder.mkdir(exist_ok=True)
        found = [example.MODEL.model_copy(update={"size": [0.5, 0.5, 1]}), Thing(id="coin-1234", name="Coin", wanted="coin", uid="1234", licence="cc0", author="B", size=[1, 1, 0.1])]
        for t in found:
            Image.new("RGB", (600, 300)).save(folder / f"{t.id}.jpg")
            (folder / f"{t.uid}.glb").write_bytes(b"x")
        return found

    monkeypatch.setattr(swarm.voice, "narrate", lambda *_, **__: Narration(example.VOICE, example.SECONDS, example.WORDS, "Charon"))
    monkeypatch.setattr(swarm.collection, "offer", offer)
    monkeypatch.setattr(swarm.collection, "bring", lambda things, _: s.brought.update(t.id for t in things))
    monkeypatch.setattr(swarm.collection.stage, "portraits", lambda things, _: {t.id: Portrait(t.id, image=b"x", size=[1, 1, 1], parts=["handle"]) for t in things})
    monkeypatch.setattr(swarm.stage, "check", check)
    monkeypatch.setattr(swarm.stage, "film", film)
    monkeypatch.setattr(swarm.reel, "finish", finish)
    monkeypatch.setattr(swarm.sources, "look_up", lambda words, about: [{"title": "Track ballast", "url": "u", "text": "Ballast holds the track in place."}])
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
    assert [(r["youtube_id"], r["status"]) for r in videos(studio)] == [("y0", "Uploaded (Private)")]
    sent = studio.youtube.channel["y0"]
    assert sent["status"]["privacyStatus"] == "private" and "Source: Track ballast (Wikipedia)" in sent["snippet"]["description"]
    timeline, scenes, _ = studio.filmed[0]
    assert timeline["handle"] == "@SochaKabhi3D" and scenes == dict(enumerate(example.SCENES))
    assert "Ballast holds the track" in next(task for shape, _, task in studio.agents.calls if shape is Script)
    tick(studio)  # nothing happens twice on one day
    assert len(studio.filmed) == 1 and len(studio.youtube.channel) == 1
    page = view.state(studio.db, studio.settings)
    assert page["run"]["status"] == "done" and page["totals"] == {"reels": 1, "views": 0}
    reel = page["reels"][0]
    assert reel["youtube_id"] == "y0" and reel["visibility"] == "private" and reel["video"] == f"/api/media/{reel['id']}.mp4"


def test_after_some_reels_the_next_series_begins(studio):
    studio.settings.series_length = 2
    assert view.state(studio.db, studio.settings)["series"] == {"name": "Train Ke Raaz", "reel": 1, "of": 2}
    tick(studio)
    assert studio.page["series"] == {"name": "Train Ke Raaz", "reel": 1, "of": 2} and studio.filmed[0][0]["series"] == "Train Ke Raaz #1"
    for _ in range(2):
        studio.make_now()
        tick(studio)
    specs = [json.loads(r["spec"]) for r in studio.db.all("SELECT spec FROM videos ORDER BY run_id")]
    assert [s["title"].split(" | ")[1] for s in specs] == ["Train Ke Raaz #1", "Train Ke Raaz #2", "Rasoi Ke Raaz #1"]
    assert "#TrainKeRaaz" in specs[0]["hashtags"] and "series: Rasoi Ke Raaz" in library._choices(specs[2])
    asked = [task for shape, _, task in studio.agents.calls if shape is Scouting]
    assert "“Train Ke Raaz”, reel 2 of about 2" in asked[1] and f"- {example.SCRIPT.question}" in asked[1] and "“Rasoi Ke Raaz”, reel 1" in asked[2]
    assert view.state(studio.db, studio.settings)["series"] == {"name": "Rasoi Ke Raaz", "reel": 2, "of": 2}


def test_after_the_first_series_the_scout_thinks_of_new_ones(studio):
    studio.settings.series_length = 1
    for number, theme in enumerate(series.FIRST):
        series.begin(studio.db, theme)
        studio.db.run("INSERT INTO videos (part_key, spec, status, views, created_at) VALUES (?, ?, 'Uploaded (Public)', 5, ?)",
                      f"REEL-{number}", json.dumps({"series": theme.name, "topic": f"Topic {number}", "title": "t"}), f"2026-12-0{number + 1}")
    assert view.state(studio.db, studio.settings)["series"] is None
    tick(studio)
    asked = next(task for shape, _, task in studio.agents.calls if shape is Theme)
    assert "“Ghar Ke Raaz” is complete" in asked and "- Train Ke Raaz: 1 reels, 5 views." in asked
    assert studio.filmed[0][0]["series"] == "Raaz Number 5 #1" and [t.name for t in series.begun(studio.db)][-1] == "Raaz Number 5"


def test_a_reel_that_was_given_up_leaves_its_number(studio):
    studio.agents.fail[Scenes] = RuntimeError("boom")
    for _ in range(3):
        tick(studio)
        studio.agents.fail[Scenes] = RuntimeError("boom")
        skip_wait(studio)
    studio.agents.fail.clear()
    studio.db.run("INSERT INTO videos (part_key, spec, status, created_at) VALUES ('REEL-lost', ?, 'Not finished', '2026-12-01')", json.dumps({"series": "Train Ke Raaz", "topic": "x"}))
    studio.make_now()
    tick(studio)
    assert studio.filmed[0][0]["series"] == "Train Ke Raaz #1" and len(series.begun(studio.db)) == 1


def test_the_page_shows_a_reel_while_it_is_made(studio):
    tick(studio)
    run = studio.page["run"]
    assert run["status"] == "running" and run["doing"] == "Filming" and len(run["ideas"]) == 3 and run["question"] == example.SCRIPT.question
    assert 50 < run["percent"] < 90 and 1 <= run["minutes_left"] <= 3  # the stand-ins filmed half of it in no time
    assert [s["text"] for s in run["scenes"]] == [b.display for b in example.SCRIPT.beats]
    assert all(s["picture"] and s["filmed"] == pytest.approx(0.5, abs=0.02) for s in run["scenes"])
    assert studio.page["reels"] == []  # nothing to see on YouTube yet
    assert set(studio.db.get("pace")) == set(pace.STEPS)  # and now this computer's own pace is known


def test_new_reels_are_public_once_someone_says_so(studio):
    studio.db.set("visibility", "public")
    tick(studio)
    assert studio.youtube.channel["y0"]["status"]["privacyStatus"] == "public"
    page = view.state(studio.db, studio.settings)
    assert page["visibility"] == page["reels"][0]["visibility"] == "public"


def test_the_clock_of_a_run():
    clock = pace.start({}, "question")
    assert pace.estimate(clock, {}, 0) == (0, 26)
    clock = pace.stop({**pace.start(clock, "filming"), "spent": 60})  # a break in the middle of the filming
    assert clock["since"] is None and clock["broken"] and set(clock["took"]) == {"question"}
    assert pace.start(clock, "question") is clock  # a finished step that is only looked at again doesn't move it
    assert pace.estimate(clock, {}, 0.5) == (71, 3)  # another minute of filming, then the finish
    assert pace.start(clock, "filming")["since"] and pace.start(clock, "finish")["took"]["filming"] == pytest.approx(60, abs=1)
    assert pace.stop({**clock, "since": "2026-12-01T09:00:00+00:00"}, count=False)["spent"] == clock["spent"]


def test_numbers_reach_the_database_and_the_analyst(studio):
    tick(studio)
    studio.db.set("analytics", {})
    tick(studio)
    row = videos(studio)[0]
    assert [row[k] for k in ("views", "likes", "comments", "watched", "shares", "followers")] == [120, 9, 0, 71.5, 6, 2] and row["checked_at"]
    told = studio.agents.calls[-1][2]
    assert "120 views, 9 likes, 0 comments, 71.5 average percent watched, 6 shares" in told
    assert "hook (question)" in told and "surprise: A train of" in told and "Try next" in studio.db.get("lessons")
    page = view.state(studio.db, studio.settings)
    assert page["reels"][0]["visibility"] == "public"  # someone made it public in YouTube Studio
    assert page["reels"][0]["views"] == page["totals"]["views"] == 120 and page["channel"] == {"name": "SochaKabhi", "handle": "@SochaKabhi3D"}


STORY = {"title": "Chitthi (Part 1/2)", "part_number": 1, "total_parts": 2, "part_label": "PART 1/2", "series_title": "Chitthi", "topic": "A letter", "core_message": "m",
         "hook": "h", "hook_type": "mid_crisis", "emotion": "e", "share_with": "s", "dialogue": [{"line": "x"}]}


def test_the_agents_know_the_earlier_videos(studio):
    assert library.used_topics(studio.db) == "None yet" and library.best_videos(studio.db) == "No numbers yet" and library.last_reels(studio.db) == "None yet"
    studio.db.run("INSERT INTO videos (part_key, run_id, spec, status, youtube_id, views, created_at) VALUES ('SER-2026-12-23_c_P1', 0, ?, 'x', 'old', 50, '2026-12-23')", json.dumps(STORY))
    studio.youtube.channel["old"] = {"snippet": {"title": STORY["title"]}}
    tick(studio)
    studio.db.run("UPDATE videos SET views = 70 WHERE youtube_id = 'y1'")
    studio.make_now()
    background = json.loads(tick(studio)["state"])["background"]
    assert background["used_topics"] == f"1. {example.SCRIPT.question}" and "(70 views)" in background["top_performers"]
    assert background["last_reels"].startswith("- Kabhi socha hai, rail ki patri")
    assert "story, part 1 of 2" in library.results(studio.db)[0] and view.state(studio.db, studio.settings)["reels"][-1]["title"] == "Chitthi (Part 1/2)"


def test_only_the_finished_reel_is_kept(studio):
    run = tick(studio)
    assert sorted(p.suffix for p in library.folder(studio.settings, run["id"]).iterdir()) == [".jpg", ".mp4"]


def test_the_button_makes_extra_videos(studio):
    tick(studio)
    studio.make_now()
    with pytest.raises(scheduler.CantStart, match="already"):
        studio.make_now()
    run = tick(studio)
    assert (run["kind"], run["status"]) == ("button", "done")
    assert len(studio.youtube.channel) == 2 and len({v["part_key"] for v in videos(studio)}) == 2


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
    studio.settings.gemini_api_key = ""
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


def test_a_story_that_was_being_made_becomes_a_reel(studio, tmp_path):
    db = studio.db
    db.run("PRAGMA user_version = 0")
    db.run("INSERT INTO prompts VALUES ('writer', 1, 'Write stories', 'now')")
    db.run("INSERT INTO runs (date, status, attempt, state, kind) VALUES (?, 'retrying', 2, '{\"stories\": []}', 'daily')", datetime.now(studio.settings.tz).date().isoformat())
    db.run("INSERT INTO videos (part_key, run_id, spec, status, created_at) VALUES ('SER-2026-12-23_c_P1', 1, ?, 'Rendering', '2026-12-23')", json.dumps(STORY))
    studio.db = DB(tmp_path / "t.db")
    assert prompts.item(studio.db, "writer")["is_default"] and studio.db.one("SELECT prompt FROM prompts WHERE agent_id = 'story writer'")
    run = tick(studio)
    assert (run["id"], run["attempt"], run["status"]) == (1, 1, "done")
    assert sorted(v["status"] for v in videos(studio)) == ["Not finished", "Uploaded (Private)"]
    prompts.save(studio.db, "writer", "Write reels")
    assert prompts.current(DB(tmp_path / "t.db"), "writer") == (1, "Write reels")  # only once


def test_a_story_that_failed_is_not_news_any_more(studio):
    studio.db.run("INSERT INTO runs (date, status, state, finished_at) VALUES ('2026-12-23', 'failed', '{\"stories\": []}', '2026-12-23T09:00:00+00:00')")
    assert view.state(studio.db, studio.settings)["run"] is None
    studio.make_now()
    assert view.state(studio.db, studio.settings)["run"]["status"] == "running"


def test_retry_resumes_and_gives_up_after_three(studio):
    studio.agents.fail[Scenes] = RuntimeError("boom")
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
    studio.agents.fail[Script] = SetupError("Out of credit")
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


@pytest.mark.parametrize("connection_error", [httpx.ConnectError, httpx2.ConnectError, httpx2.ConnectTimeout])
def test_a_lost_internet_connection_uses_no_attempt(studio, connection_error):
    wrapped = RuntimeError("The model did not answer")
    wrapped.__cause__ = connection_error("All connection attempts failed")
    studio.agents.fail[Review] = wrapped
    run = tick(studio)
    assert (run["status"], run["attempt"], run["error"]) == ("waiting", 1, "No internet connection right now")
    skip_wait(studio)
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("done", 1)


def test_broken_upload_connection_gets_a_short_retry_without_using_an_attempt(studio, monkeypatch):
    insert = studio.youtube._insert

    def uploaded_without_response(*args):
        insert(*args)
        raise BrokenPipeError("socket closed before the upload was acknowledged")

    monkeypatch.setattr(studio.youtube, "_insert", uploaded_without_response)
    waiting = tick(studio)
    retry_in = datetime.fromisoformat(waiting["next_attempt_at"]) - datetime.now().astimezone()
    assert waiting["status"] == "waiting" and waiting["attempt"] == 1
    assert timedelta(seconds=50) < retry_in <= timedelta(minutes=1)
    skip_wait(studio)
    done = tick(studio)
    assert done["status"] == "done" and done["attempt"] == 1
    assert len(studio.youtube.channel) == 1


def test_upload_that_was_cut_off_is_not_sent_twice(studio):
    studio.youtube.fail_insert = ConnectionError("lost")
    assert tick(studio)["status"] == "retrying"
    skip_wait(studio)
    assert tick(studio)["status"] == "done"
    assert len(studio.youtube.channel) == 1 and len(studio.filmed) == 1


def by_hand(studio, title="Railway track par patthar kyun?"):
    studio.youtube.channel["hand"] = {"snippet": {"title": title}}


def test_videos_that_were_uploaded_by_hand_are_on_the_page_too(studio):
    by_hand(studio)
    studio.youtube.sync_numbers(studio.db)
    tick(studio)
    studio.youtube.channel["y1"]["snippet"]["title"] = "A better title"  # changed in YouTube Studio
    studio.youtube.sync_numbers(studio.db)
    page = view.state(studio.db, studio.settings)
    assert [(r["title"], r["poster"], r["video"]) for r in page["reels"]][1] == ("Railway track par patthar kyun?", "hand.jpg", "")
    assert page["reels"][0]["title"] == "A better title" and page["totals"] == {"reels": 2, "views": 240}
    scout = next(task for shape, _, task in studio.agents.calls if shape is Scouting)
    assert "1. Railway track par patthar kyun?" in scout  # nobody asks the same question again
    assert "uploaded by hand" in library.results(studio.db)[0]
    del studio.youtube.channel["hand"]
    studio.youtube.sync_numbers(studio.db)
    assert view.state(studio.db, studio.settings)["totals"]["reels"] == 1


def test_the_numbers_are_read_again_when_somebody_comes_back(studio, monkeypatch):
    monkeypatch.setattr(scheduler, "NUMBERS_PAUSE", 0)
    read = []
    monkeypatch.setattr(studio.youtube, "sync_numbers", lambda _: read.append(1))

    async def visit():
        job = asyncio.create_task(studio.keep_numbers_fresh())
        for times in (1, 2, 3):
            await asyncio.sleep(0.05)
            assert len(read) == times
            studio.looked_at.set()
        job.cancel()
    asyncio.run(visit())


def test_reading_the_numbers_during_an_upload_does_not_double_a_reel(studio):
    studio.youtube.fail_insert = OSError("connection lost")
    tick(studio)
    studio.youtube.sync_numbers(studio.db)  # the video did arrive, and looks like one that was uploaded by hand
    assert len(videos(studio)) == 2
    skip_wait(studio)
    tick(studio)
    assert [v["youtube_id"] for v in videos(studio)] == ["y0"] and len(studio.youtube.channel) == 1


def test_nothing_starts_without_setup(studio):
    studio.settings.gemini_api_key = ""
    assert tick(studio) is None
    assert [m["label"] for m in view.state(studio.db, studio.settings)["missing"]] == ["Gemini or OpenAI"]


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
    assert run["status"] == "retrying" and "No script got past" in run["error"]
    assert "scripts" not in json.loads(run["state"]) and not studio.filmed


def with_mistakes(studio, count, misleads=True):
    """The critic finds something in the facts of its first answers."""
    original = studio.agents.ask

    async def ask(system, task, shape, check=None, fast=False):
        answer = await original(system, task, shape, check, fast)
        if shape is Review and len([c for c in studio.agents.calls if c[0] is Review]) <= count:
            for v in answer.verdicts:
                v.mistakes = [Mistake(beat=3, claim="the wheel carries 11 kilos", truth="it carries 11 tons", misleads=misleads)]
        return answer
    studio.agents.ask = ask


def test_a_wrong_fact_goes_back_to_the_writer(studio):
    with_mistakes(studio, 1)
    assert tick(studio)["status"] == "done"
    rewrite = [task for shape, _, task in studio.agents.calls if shape is Script][-1]
    assert "the wheel carries 11 kilos. Right is: it carries 11 tons" in rewrite and "Track ballast" in rewrite


def test_a_loose_word_does_not_stop_a_good_script(studio):
    with_mistakes(studio, 9, misleads=False)
    run = tick(studio)
    assert run["status"] == "done" and json.loads(run["state"])["dropped"] == []
    rewrite = [task for shape, _, task in studio.agents.calls if shape is Script][-1]
    assert "False claims, which have to go:\n- none\nLoose claims, better if they are exact:\n- Beat 3: the wheel carries 11 kilos" in rewrite


def test_the_next_best_script_replaces_one_that_stays_wrong(studio):
    with_mistakes(studio, 3)  # the first judgement and both rewrites of the best script
    run = tick(studio)
    state = json.loads(run["state"])
    assert run["status"] == "done" and len(state["dropped"]) == 1 and state["chosen"] not in state["dropped"]
    assert any("says something false: the wheel carries 11 kilos" in e["message"] for e in studio.db.all("SELECT message FROM events"))


def test_a_reel_with_a_wrong_fact_is_never_made(studio):
    with_mistakes(studio, 7)  # the first judgement, and two rewrites of each of the three scripts
    run = tick(studio)
    assert run["status"] == "retrying" and "No script got past" in run["error"] and not studio.filmed
    skip_wait(studio)
    assert tick(studio)["status"] == "done"
    assert [c[0] for c in studio.agents.calls].count(Scouting) == 2  # with new questions


def directed(studio, *answers):
    """The director's answers, one after another. Each is a dict of beats and their code, and of names and the code of things."""
    original, left = studio.agents.ask, list(answers)

    async def ask(system, task, shape, check=None, fast=False):
        if shape is not Scenes or not left:
            return await original(system, task, shape, check, fast)
        studio.agents.calls.append((shape, system, task))
        codes = left.pop(0).items()
        answer = Scenes(built=[Built(name=n, code=c) for n, c in codes if isinstance(n, str)], scenes=[Scene(beat=b, idea="", code=c) for b, c in codes if isinstance(b, int)])
        check(answer)
        return answer
    studio.agents.ask = ask


ALL = {n: f"code {n}" for n in range(1, 9)}


def test_the_director_sees_the_pictures_and_repairs_a_scene(studio):
    studio.bad = {"code 2": "ReferenceError: x is not defined", "worse": "TypeError"}
    directed(studio, ALL, {2: "better", 3: "worse"}, {})
    assert tick(studio)["status"] == "done"
    assert studio.filmed[0][1] == {i: "better" if i == 1 else f"code {i + 1}" for i in range(8)}  # and the worse one is not used
    looked = [task for shape, _, task in studio.agents.calls if shape is Scenes][1]
    assert sum(block["type"] == "image" for block in looked) == 9 and "x is not defined" in str(looked)  # a sheet of models and 8 scenes


PUMP = {**ALL, 1: "P.model('Hand Pump')", 2: "P.model('elephant-64bc') P.model('hand-pump')", "Hand Pump": "return pump"}


def test_models_get_credit_and_things_are_kept(studio):
    directed(studio, PUMP, {})
    assert tick(studio)["status"] == "done"
    assert studio.searched[:4] == ["railway track / rail track", "train", "train wheel", "stone / rock"]
    first = next(task for shape, _, task in studio.agents.calls if shape is Scenes)
    assert "`elephant-64bc`" in str(first) and sum(block["type"] == "image" for block in first) == 1
    _, scenes, things = studio.filmed[0]
    assert scenes[0] == "P.model('hand-pump')" and things["hand-pump"] == "return pump"
    description = json.loads(videos(studio)[0]["spec"])["description"]
    assert "“Elephant” by hendrikReyneke, CC BY 4.0, https://sketchfab.com/3d-models/64bced0aa85b4723bc398ea579b21350" in description and "Coin" not in description
    pump, elephant = sorted(collection.owned(studio.db), key=lambda t: t.uid)
    assert (pump.id[:10], pump.name, pump.code, pump.parts, pump.uses) == ("hand-pump-", "hand pump", "return pump", ["handle"], 1)
    assert elephant.id == "elephant-64bc" and elephant.how == {"height": 3} and elephant.uses == 1
    assert sorted(p.suffix for p in collection.folder(studio.settings).iterdir()) == [".glb", ".jpg", ".jpg"]  # the coin was only looked at


def test_the_starter_set_is_always_there(studio):
    directed(studio, {**ALL, 1: "P.model('car') P.model('rail-switch')", 2: "P.model('garage')", "garage": "return K.group(P.model('truck'))"}, {})
    assert tick(studio)["status"] == "done"
    assert {"car", "rail-switch", "garage", "truck"} <= studio.brought and "bus" not in studio.brought
    first = str(next(task for shape, _, task in studio.agents.calls if shape is Scenes))
    assert "- `rail-switch`: where one track splits into two" in first and "`truck`" in first and "P.truck(" not in first
    description = json.loads(videos(studio)[0]["spec"])["description"]
    assert description.count("sketchfab.com") == 2  # the car and the truck inside the garage
    assert [t.name for t in collection.owned(studio.db)] == ["garage"]


def test_a_better_thing_replaces_the_old_one_in_all_scenes(studio):
    directed(studio, PUMP, {"hand-pump": "return better"}, {})
    assert tick(studio)["status"] == "done" and studio.filmed[0][2]["hand-pump"] == "return better"


def test_a_worse_thing_is_not_used(studio):
    studio.bad = {"return worse": "TypeError"}
    directed(studio, PUMP, {"hand-pump": "return worse", 1: "P.model('hand-pump') // new", 3: "better"}, {})
    assert tick(studio)["status"] == "done"
    _, scenes, things = studio.filmed[0]
    assert things["hand-pump"] == "return pump" and scenes[0] == "P.model('hand-pump')" and scenes[2] == "better"


def test_a_reel_is_made_without_models(studio):
    studio.offline = True
    directed(studio, ALL, {})
    assert tick(studio)["status"] == "done" and not studio.db.all("SELECT * FROM things")
    assert any("could not be reached" in e["message"] for e in studio.db.all("SELECT * FROM events"))
    first = str(next(task for shape, _, task in studio.agents.calls if shape is Scenes))
    assert "`rail-switch`" in first and "`truck`" not in first and "P.truck(" in first  # the simple shapes are back


def test_a_scene_that_never_works_is_left_out(studio):
    studio.bad = {"code 2": "broken"}
    directed(studio, ALL, {2: "code 2"}, {2: "code 2"}, {2: "code 2"})
    assert tick(studio)["status"] == "done"
    timeline, scenes, _ = studio.filmed[0]
    assert len(timeline["beats"]) == 7 and scenes[1] == "code 3" and timeline["beats"][0]["end"] == timeline["beats"][1]["start"] > 5


def test_too_many_broken_scenes_fail_the_attempt(studio):
    studio.bad = dict.fromkeys(ALL.values(), "broken")
    directed(studio, ALL, ALL, ALL, ALL)
    run = tick(studio)
    assert run["status"] == "retrying" and "8 of 8 scenes" in run["error"] and "takes" not in json.loads(run["state"])
    skip_wait(studio)
    assert tick(studio)["status"] == "done"


def test_an_interrupted_director_goes_on_where_it_stopped(studio):
    directed(studio, ALL)
    studio.agents.fail[Scenes] = QuotaError("overloaded", 10)
    assert tick(studio)["status"] == "waiting"
    skip_wait(studio)
    assert tick(studio)["status"] == "done" and studio.filmed[0][1][0] == "code 1"


def test_the_handle_comes_from_the_channel(studio):
    assert studio.youtube.handle() == "@SochaKabhi3D"  # spelled as in the settings
    studio.youtube.custom_url = "@another"
    assert studio.youtube.handle() == "@another"


def test_prompt_edits_wait_for_the_next_run(studio):
    studio.agents.fail[Scenes] = RuntimeError("boom")
    tick(studio)
    prompts.save(studio.db, "director", "New director prompt")
    skip_wait(studio)
    tick(studio)
    assert "New director prompt" not in {system for _, system, _ in studio.agents.calls}
    studio.db.run("DELETE FROM runs")
    studio.db.run("DELETE FROM videos")
    tick(studio)
    assert "New director prompt" in {system for shape, system, _ in studio.agents.calls if shape is Scenes}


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


def test_script_rules():
    good = example.SCRIPT
    swarm.check_script(good)
    for spoil, text in (
        (lambda s: s.beats.__delitem__(slice(3)), "5 beats"),
        (lambda s: s.beats.__delitem__(slice(5, None)), "5 beats"),
        (lambda s: setattr(s.beats[0], "line", "Only Latin"), "Devanagari"),
        (lambda s: setattr(s.beats[2], "line", "मेरे पास 20 टन हैं"), "“2”"),
        (lambda s: setattr(s.beats[1], "display", "सस्ता जुगाड़?"), "Latin"),
        (lambda s: setattr(s.beats[1], "display", "Is it a cheap trick? No!"), "same words"),
        (lambda s: s.hook_options.pop(), "three different openings"),
        (lambda s: setattr(s.beats[7], "line", " ".join(["रेल"] * 40)), "40 words"),
    ):
        script = good.model_copy(deep=True)
        spoil(script)
        with pytest.raises(BadOutput, match=text):
            swarm.check_script(script)


def test_scene_rules():
    def scenes(*beats):
        return Scenes(built=[], scenes=[Scene(beat=b, idea="", code="x") for b in beats])
    swarm.check_scenes(scenes(2, 1), {1, 2}, {1, 2})
    swarm.check_scenes(scenes(2), {2}, {1, 2, 3})
    for found, needed in ((scenes(1), {1, 2}), (scenes(1, 1, 2), {1}), (scenes(4), set())):
        with pytest.raises(BadOutput):
            swarm.check_scenes(found, needed, {1, 2, 3})


def test_one_weak_mark_pulls_the_score_down():
    marks = {"hook": 9, "clarity": 9, "surprise": 9, "pictures": 9, "hindi": 9, "sharing": 4}
    verdict = Verdict(draft=0, mistakes=[], **marks, safe_to_publish=True, strengths="", fixes=[])
    assert verdict.score == 6.9 and swarm.weakest(verdict) == "sharing"


def test_hashtags_and_titles_fit_youtube():
    assert swarm.clean(" <b>Kyun?</b> ") == "bKyun?/b"
    assert swarm.hashtags(["#Shorts", "Hindi Facts", "#"]) == "#Shorts #HindiFacts"
