"""Agents, scheduler and publishing against stand-ins for OpenAI, the renderer and Google."""
import asyncio
import json
import sqlite3
from datetime import datetime, timedelta

import pytest
from app import prompts, scheduler, swarm, view
from app.config import Settings
from app.db import DB
from app.demo import fake_answer
from app.errors import QuotaError, SetupError
from app.google_tools import Google, column
from app.llm import BadOutput
from app.schemas import RenderResult, Review, Scouting, ShotList, Story, Verdict


class FakeCall:
    def __init__(self, answer):
        self.answer = answer

    def execute(self):
        return self.answer() if callable(self.answer) else self.answer

    def next_chunk(self, num_retries=0):
        return None, self.execute()


class FakeGoogle(Google):
    """The real Google class with an in-memory Sheet, Drive and YouTube underneath."""

    def __init__(self, settings):
        super().__init__(settings)
        self.grid, self.drive, self.youtube = [], {}, {}
        self.fail_insert = None

    def _service(self, name, version):
        return getattr(self, f"_{name}")()

    def _sheets(self):
        fake = self

        class Values:
            def spreadsheets(self): return self
            def values(self): return self
            def get(self, **_): return FakeCall({"values": [list(r) for r in fake.grid]})

            def _put(self, where, values):
                cell = where.split("!")[1]
                letters, row = cell.rstrip("0123456789"), int(cell.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
                col = next(i for i in range(200) if column(i) == letters)
                while len(fake.grid) < row:
                    fake.grid.append([])
                line = fake.grid[row - 1]
                line.extend([""] * (col + len(values[0]) - len(line)))
                line[col:col + len(values[0])] = values[0]

            def update(self, range, body, **_): return FakeCall(lambda: self._put(range, body["values"]))
            def batchUpdate(self, body, **_): return FakeCall(lambda: [self._put(d["range"], d["values"]) for d in body["data"]])
            def append(self, body, **_): return FakeCall(lambda: fake.grid.extend(body["values"]))
        return Values()

    def _drive(self):
        fake = self

        class Files:
            def files(self): return self

            def list(self, q, **_):
                return FakeCall({"files": [{"id": i, "webViewLink": f"drive/{i}"} for i, key in fake.drive.items() if f"'{key}'" in q]})

            def create(self, body, **_):
                def go():
                    new = f"d{len(fake.drive)}"
                    fake.drive[new] = body["appProperties"]["partKey"]
                    return {"id": new, "webViewLink": f"drive/{new}"}
                return FakeCall(go)
        return Files()

    def _youtube(self):
        fake = self

        class Tube:
            def videos(self): return self
            def channels(self): return self
            def playlistItems(self): return self

            def insert(self, body, **_):
                def go():
                    new = f"y{len(fake.youtube)}"
                    fake.youtube[new] = body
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
                        {"snippet": {"title": b["snippet"]["title"], "resourceId": {"videoId": i}}} for i, b in fake.youtube.items()]})
                return FakeCall({"items": [{"id": i, "statistics": {"viewCount": "120", "likeCount": "9"}} for i in id.split(",")]})
        return Tube()

    _youtubeAnalytics = _youtube


class FakeLLM:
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
        cloudflare_api_token="x", google_client_id="x", google_client_secret="x", google_sheet_id="x")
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
    s.llm, s.google, s.rendered = FakeLLM(), FakeGoogle(settings), rendered
    return s


def tick(studio):
    asyncio.run(studio.tick())
    return studio.db.one("SELECT * FROM runs ORDER BY id DESC LIMIT 1")


def skip_wait(studio):
    studio.db.run("UPDATE runs SET next_attempt_at = NULL")


def sheet(studio):
    head, *rows = studio.google.grid
    return [dict(zip(head, r, strict=False)) for r in rows]


def test_full_day(studio):
    run = tick(studio)
    assert run["status"] == "done" and run["attempt"] == 1
    rows = sheet(studio)
    assert [r["Part Number"] for r in rows] == [1, 2]
    assert all(r["YouTube URL"].endswith(r["YouTube Video ID"]) and r["Status"] == "Uploaded (Private)" for r in rows)
    assert {b["status"]["privacyStatus"] for b in studio.google.youtube.values()} == {"private"}
    tick(studio)  # nothing happens twice on one day
    assert len(studio.rendered) == 2 and len(studio.google.youtube) == 2


def test_numbers_reach_the_sheet_and_the_analyst(studio):
    tick(studio)
    studio.db.set("analytics", {})
    tick(studio)
    row = sheet(studio)[0]
    assert row["Hook Type"] == "mid_crisis" and row["Share With"] and row["Watched %"] == 71.5 and row["Shares"] == 6
    assert "71.5 average percent watched, 6 shares" in studio.llm.last_task and "hook (mid_crisis)" in studio.llm.last_task
    assert sheet(studio)[0]["Views"] == 120 and sheet(studio)[0]["Likes"] == 9 and sheet(studio)[0]["Comments"] == 0
    assert "Try next" in studio.db.get("lessons")
    assert view.state(studio.db, studio.settings)["videos"][0]["views"] == 120


def test_sheet_from_n8n_keeps_its_columns(studio):
    studio.google.grid = [["Topic", "Views", "My notes"], ["Old topic", "15", "keep me"]]
    tick(studio)
    assert studio.google.grid[0][:3] == ["Topic", "Views", "My notes"]
    assert studio.google.grid[1][:3] == ["Old topic", "15", "keep me"]
    assert "Old topic" in json.loads(studio.db.one("SELECT state FROM runs")["state"])["background"]["used_topics"]


def test_the_button_makes_extra_videos(studio):
    tick(studio)
    studio.make_now()
    with pytest.raises(scheduler.CantStart, match="already"):
        studio.make_now()
    run = tick(studio)
    assert (run["kind"], run["status"]) == ("button", "done")
    assert len(studio.google.youtube) == 4 and len({r["Part Key"] for r in sheet(studio)}) == 4
    studio.make_now()
    assert tick(studio)["id"] == 3 and len(set(studio.rendered)) == 6


def test_the_button_does_not_replace_the_daily_video(studio):
    studio.settings.production_time = "23:59:59.999999"
    studio.make_now()
    assert tick(studio)["kind"] == "button"
    studio.settings.production_time = "00:00"
    assert tick(studio)["kind"] == "daily"


def test_the_button_tries_a_paused_run_again(studio):
    studio.llm.fail[Scouting] = QuotaError("Limit", 600)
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
        INSERT INTO runs (id, date, status) VALUES (7, '2026-12-22', 'done');""")
    con.close()
    for _ in range(2):
        db = DB(tmp_path / "old.db")
        assert [(r["id"], r["kind"], r["status"]) for r in db.all("SELECT * FROM runs")] == [(7, "daily", "done")]
    db.run("INSERT INTO runs (date, status, kind) VALUES ('2026-12-22', 'running', 'button')")


def test_retry_resumes_and_gives_up_after_three(studio):
    studio.llm.fail[ShotList] = RuntimeError("boom")
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("retrying", 1) and "boom" in run["error"]
    assert tick(studio)["attempt"] == 1  # still waiting
    skip_wait(studio)
    assert tick(studio)["status"] == "done"
    assert [c[0] for c in studio.llm.calls].count(Scouting) == 1  # finished steps are not repeated


def test_gives_up_after_three_attempts(studio):
    for _ in range(3):
        studio.llm.fail[Scouting] = RuntimeError("down")
        run = tick(studio)
        skip_wait(studio)
    assert run["status"] == "failed" and run["attempt"] == 3
    assert tick(studio)["id"] == run["id"]


def test_setup_and_quota_pauses_use_no_attempt(studio):
    studio.llm.fail[Story] = SetupError("Out of credit")
    studio.settings.writer_count = 1
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("waiting", 1)
    studio.llm.fail[Review] = QuotaError("Limit", 60)
    skip_wait(studio)
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("waiting", 1)
    assert datetime.fromisoformat(run["next_attempt_at"]) > datetime.now().astimezone() + timedelta(minutes=55)
    skip_wait(studio)
    run = tick(studio)
    assert (run["status"], run["attempt"]) == ("done", 1)


def test_upload_that_was_cut_off_is_not_sent_twice(studio):
    studio.google.fail_insert = ConnectionError("lost")
    assert tick(studio)["status"] == "retrying"
    skip_wait(studio)
    assert tick(studio)["status"] == "done"
    assert len(studio.google.youtube) == 2 and len(studio.google.drive) == 2 and len(sheet(studio)) == 2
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
    original = studio.llm.ask

    async def ask(system, task, shape, check=None, fast=False):
        return reject(shape, task) if shape is Review else await original(system, task, shape, check, fast)
    studio.llm.ask = ask
    run = tick(studio)
    assert run["status"] == "retrying" and "rejected" in run["error"]
    assert "stories" not in json.loads(run["state"]) and not studio.rendered


def test_prompt_edits_wait_for_the_next_run(studio):
    studio.llm.fail[ShotList] = RuntimeError("boom")
    tick(studio)
    prompts.save(studio.db, "director", "New director prompt")
    skip_wait(studio)
    tick(studio)
    assert "New director prompt" not in {system for _, system in studio.llm.calls}
    studio.db.run("DELETE FROM runs")
    studio.db.run("DELETE FROM videos")
    tick(studio)
    assert "New director prompt" in {system for shape, system in studio.llm.calls if shape is ShotList}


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
