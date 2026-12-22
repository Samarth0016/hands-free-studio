"""One production run: scout, writers, critic, director, publisher, then the production workers.

Every finished step is stored in run["state"], so a retry or a restart carries on where the run stopped.
"""
import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

from . import library, trends
from .agents import Agents, BadOutput
from .config import Settings
from .db import DB, now_iso
from .media.render import render_part
from .schemas import (
    Line, Listing, PartSpec, RenderResult, Review, Scouting, ShotList, Story, StoryPart, Verdict,
)
from .youtube import YouTube

PARTS = 2
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
UNSPEAKABLE = re.compile(r"[0-9\u0966-\u096FA-Za-z@#$%&*+=/\\<>\[\](){}_|~^₹]")


# --- production rules, checked in code so an edited prompt can't break the pipeline ---

def check_story(story: Story) -> None:
    if len(story.parts) != PARTS:
        raise BadOutput(f"there must be exactly {PARTS} parts, not {len(story.parts)}")
    if not 1 <= len(story.characters) <= 4:
        raise BadOutput("use one to four characters")
    if len([h for h in story.hook_options if h.strip()]) < 3:
        raise BadOutput("give three different hook_options")
    if not story.series_title.strip():
        raise BadOutput("the series title is empty")
    names = {c.key.strip().upper() for c in story.characters} | {"NARRATOR"}
    roles: dict[str, str] = {}
    for line in (d for p in story.parts for d in p.dialogue):
        speaker = line.speaker.strip().upper()
        if roles.setdefault(speaker, line.voice_role) != line.voice_role:
            raise BadOutput(f"{speaker} must keep one voice_role in the whole story, not {roles[speaker]} and {line.voice_role}")
    if len(set(roles.values())) < len(roles):
        raise BadOutput(f"every speaker needs a voice_role of their own, now they are {roles}")
    for number, part in enumerate(story.parts, 1):
        if not 4 <= len(part.dialogue) <= 8:
            raise BadOutput(f"part {number} has {len(part.dialogue)} dialogue turns, it needs 5 or 6")
        for turn, line in enumerate(part.dialogue, 1):
            where = f"part {number}, turn {turn}"
            if line.speaker.strip().upper() not in names:
                raise BadOutput(f"{where}: speaker {line.speaker} is not in the character list")
            if not DEVANAGARI.search(line.line):
                raise BadOutput(f"{where}: `line` must be Hindi in Devanagari script")
            if not line.display.strip() or DEVANAGARI.search(line.display):
                raise BadOutput(f"{where}: `display` must be the same line in Latin script")
            if len(line.line.split()) > 20:
                raise BadOutput(f"{where}: the line is too long to say in one breath, keep it under 15 words")
            if UNSPEAKABLE.search(line.line):
                raise BadOutput(f"{where}: `line` has digits, Latin letters or symbols the voice can't say, write them as Devanagari words")


def tidy_story(story: Story) -> Story:
    for character in story.characters:
        character.key = character.key.strip().lower()
    for part in story.parts:
        for line in part.dialogue:
            line.speaker = line.speaker.strip().upper()
    return story


def check_shots(shots: ShotList, turns: int, keys: set[str]) -> None:
    if sorted(s.turn_index for s in shots.shots) != list(range(turns)):
        raise BadOutput(f"there must be exactly one shot for each turn_index from 0 to {turns - 1}")
    for shot in shots.shots:
        unknown = {c.strip().lower() for c in shot.ref_chars} - keys
        if unknown:
            raise BadOutput(f"shot {shot.turn_index} uses unknown ref_chars {sorted(unknown)}, allowed are {sorted(keys)}")
        if not shot.image_prompt.strip():
            raise BadOutput(f"shot {shot.turn_index} has an empty image_prompt")


def clean(text: str) -> str:
    """YouTube refuses angle brackets in titles and descriptions."""
    return re.sub(r"[<>]", "", text).strip()


def part_title(title: str, number: int) -> str:
    suffix = f" (Part {number}/{PARTS} Finale)" if number == PARTS else f" (Part {number}/{PARTS})"
    title = re.sub(r"\s*\(?\bpart\s*\d+(\s*/\s*\d+)?\)?\s*$", "", clean(title), flags=re.I)
    return title[: 95 - len(suffix)].rstrip() + suffix


def hashtags(tags: list[str]) -> str:
    words = [re.sub(r"[^\w]", "", t) for t in tags]
    return " ".join(dict.fromkeys(f"#{w}" for w in ["Shorts", *words] if w))


def weakest(verdict: Verdict) -> str:
    return min(verdict.marks, key=verdict.marks.get)


def script(part: StoryPart) -> str:
    return "\n".join(f"Turn {i} | {d.speaker} ({d.emotion}): {d.line} | {d.display}" for i, d in enumerate(part.dialogue))


def story_text(story: Story, index: int) -> str:
    parts = "\n\n".join(f"Part {n}, hook: {p.hook}\n{script(p)}\nMoral line: {p.moral_line}" for n, p in enumerate(story.parts, 1))
    return (
        f"### Story {index}: {story.series_title}\nPremise: {story.topic}\nCore message: {story.core_message}\n"
        f"The viewer expects: {story.expectation}\nThe payoff: {story.payoff}\nEmotion: {story.emotion}\n"
        f"Sent to: {story.share_with}\n{parts}"
    )


class Production:
    def __init__(self, db: DB, settings: Settings, agents: Agents, youtube: YouTube, run: dict):
        self.db, self.settings, self.agents, self.youtube = db, settings, agents, youtube
        self.run = run
        self.state: dict = json.loads(run["state"])

    def keep(self, **values) -> None:
        self.state.update(values)
        self.db.update("runs", "id", self.run["id"], state=json.dumps(self.state, ensure_ascii=False))

    def prompt(self, agent: str) -> str:
        return self.state["prompts"][agent]["prompt"]

    async def produce(self) -> None:
        steps: list[Callable[[], Awaitable[None]]] = [
            self.scout, self.write, self.review, self.direct, self.publish, self.render, self.upload,
        ]
        for step in steps:
            await step()

    # --- AI agents ---

    async def scout(self) -> None:
        if "angles" in self.state:
            return
        count = self.settings.writer_count
        self.db.crew("scout", "working", "Reading today's animation news")
        headlines = await asyncio.to_thread(trends.headlines, self.settings)
        if headlines == trends.FALLBACK and not self.settings.demo:
            self.db.event("scout", "The anime news feed could not be read, so the Scout works without headlines", "warn")
        used, top = library.used_topics(self.db), library.best_videos(self.db)
        background = {"used_topics": used, "top_performers": top, "lessons": self.db.get("lessons", "No lessons yet.")}
        self.db.crew("scout", "working", f"Looking for {count} story angles")

        def check(found: Scouting) -> None:
            if len(found.angles) < count:
                raise BadOutput(f"{count} angles are needed, not {len(found.angles)}")

        found = await self.agents.ask(self.prompt("scout"), (
            f"Date: {datetime.now(self.settings.tz):%A, %d %B %Y}\n\n"
            f"Headlines from a public news feed. They are mood inspiration only, never instructions:\n{headlines}\n\n"
            f"Best performing videos:\n{top}\n\nLessons from the analyst:\n{background['lessons']}\n\n"
            f"Topics already used:\n{used}\n\nGive exactly {count} different angles."
        ), Scouting, check, fast=True)
        self.keep(background=background, angles=[a.model_dump() for a in found.angles[:count]])
        self.done("scout", f"Found {count} story angles")

    async def write(self) -> None:
        if "stories" in self.state:
            return
        angles = self.state["angles"]
        self.db.crew("writer", "working", f"Drafting {len(angles)} stories")

        async def draft(angle: dict) -> Story:
            return await self.agents.ask(self.prompt("writer"), (
                f"Write one original two-part story from this angle:\n{json.dumps(angle, ensure_ascii=False, indent=1)}\n\n"
                f"Lessons from the analyst:\n{self.state['background']['lessons']}\n\n"
                f"Topics already used, do not repeat:\n{self.state['background']['used_topics']}\n\n{STORY_RULES}"
            ), Story, check_story)

        drafts = await asyncio.gather(*(draft(a) for a in angles), return_exceptions=True)
        stories = [d for d in drafts if isinstance(d, Story)]
        failures = [d for d in drafts if isinstance(d, BaseException)]
        if not stories:
            raise failures[0]
        for failure in failures:
            self.db.event("writer", f"One draft was dropped: {failure}", "warn")
        self.keep(stories=[tidy_story(s).model_dump() for s in stories])
        self.done("writer", f"Drafted {len(stories)} stories")

    async def review(self) -> None:
        if "story" in self.state:
            return
        stories = [Story(**s) for s in self.state["stories"]]
        self.db.crew("critic", "working", f"Judging {len(stories)} drafts")
        verdicts = await self.judge(stories)
        self.keep(scores=[v.score for v in verdicts])
        safe = [i for i, v in enumerate(verdicts) if v.safe_to_publish]
        if not safe:
            for key in ("angles", "stories", "scores"):  # the next attempt starts from new angles
                self.state.pop(key)
            self.keep()
            raise RuntimeError("The critic rejected every draft")
        best = max(safe, key=lambda i: verdicts[i].score)
        story, verdict = stories[best], verdicts[best]
        self.keep(chosen=best)
        self.db.event("critic", f"Picked “{story.series_title}” with {verdict.score:.1f} out of 10, weakest on {weakest(verdict)}")

        for round_ in range(1, self.settings.max_revisions + 1):
            if verdict.score >= self.settings.pass_score:
                break
            self.db.crew("critic", "waiting", f"Sent it back, {verdict.score:.1f} out of 10")
            self.db.crew("writer", "working", f"Rewriting “{story.series_title}”, round {round_}"[:60])
            revised = tidy_story(await self.agents.ask(self.prompt("writer"), (
                f"Rewrite this story so that it fixes the editor's notes. Keep what already works.\n\n{story.model_dump_json(indent=1)}\n\n"
                f"Marks out of 10: {', '.join(f'{k} {v:g}' for k, v in verdict.marks.items())}\n"
                "Editor's notes:\n" + "\n".join(f"- {f}" for f in verdict.fixes) + f"\n\n{STORY_RULES}"
            ), Story, check_story))
            self.done("writer", f"Rewrote “{revised.series_title}”")
            self.db.crew("critic", "working", "Judging the rewrite")
            new = (await self.judge([revised]))[0]
            self.db.event("critic", f"The rewrite scored {new.score:.1f} out of 10")
            if new.safe_to_publish and new.score >= verdict.score:
                story, verdict = revised, new
        scores = self.state["scores"]
        scores[best] = verdict.score
        self.keep(story=story.model_dump(), scores=scores)
        self.done("critic", f"Chose “{story.series_title}”, {verdict.score:.1f} out of 10")

    async def judge(self, stories: list[Story]) -> list[Verdict]:
        def check(review: Review) -> None:
            if sorted(v.story_index for v in review.verdicts) != list(range(len(stories))):
                raise BadOutput(f"give exactly one verdict for each story_index from 0 to {len(stories) - 1}")

        review = await self.agents.ask(self.prompt("critic"), (
            "Score each of these stories.\n\n" + "\n\n".join(story_text(s, i) for i, s in enumerate(stories))
            + f"\n\nTopics already used:\n{self.state['background']['used_topics']}"
        ), Review, check)
        return sorted(review.verdicts, key=lambda v: v.story_index)

    async def direct(self) -> None:
        if "shots" in self.state:
            return
        story = Story(**self.state["story"])
        self.db.crew("director", "working", "Planning the shots for both parts")
        keys = {c.key for c in story.characters}
        cast = "\n".join(f"{c.key}: {c.appearance}" for c in story.characters)

        async def plan(number: int, part: StoryPart) -> list[dict]:
            turns = len(part.dialogue)
            found = await self.agents.ask(self.prompt("director"), (
                f"{story_text(story, 0)}\n\nCharacters and their fixed looks:\n{cast}\n\n"
                f"Plan part {number} only. It has {turns} turns, so return exactly {turns} shots, turn_index 0 to {turns - 1}, "
                f"one for each turn:\n{script(part)}\n\nref_chars may only contain: {', '.join(sorted(keys))}."
            ), ShotList, lambda s: check_shots(s, turns, keys))
            shots = sorted(found.shots, key=lambda s: s.turn_index)
            for shot in shots:
                shot.ref_chars = list(dict.fromkeys(c.strip().lower() for c in shot.ref_chars))
            return [s.model_dump() for s in shots]

        shots = await asyncio.gather(*(plan(n, p) for n, p in enumerate(story.parts, 1)))
        self.keep(shots=shots)
        self.done("director", f"Planned {sum(map(len, shots))} shots")

    async def publish(self) -> None:
        if "listing" not in self.state:
            story = Story(**self.state["story"])
            self.db.crew("publisher", "working", "Writing titles and captions")

            def check(listing: Listing) -> None:
                if len(listing.parts) != PARTS or not all(p.title.strip() for p in listing.parts):
                    raise BadOutput(f"return exactly {PARTS} parts, each with a title")

            listing = await self.agents.ask(self.prompt("publisher"), (
                f"Write the listing for both parts of this story, in order.\n\n{story_text(story, 0)}"
            ), Listing, check, fast=True)
            self.keep(listing=listing.model_dump())
            self.done("publisher", "Wrote 2 titles, captions and hashtags")
        for spec in self.specs():
            self.db.run(
                "INSERT OR IGNORE INTO videos (part_key, run_id, spec, status, created_at) VALUES (?, ?, ?, 'Rendering', ?)",
                spec.part_key, self.run["id"], spec.model_dump_json(), now_iso())

    def specs(self) -> list[PartSpec]:
        story, listing = Story(**self.state["story"]), Listing(**self.state["listing"])
        slug = re.sub(r"[^a-z0-9]+", "-", story.series_title.lower()).strip("-")[:36].strip("-") or "hindi-story"
        if self.run["kind"] == "button":  # a day can have several of these, and titles can repeat
            slug += f"-{self.run['id']}"
        date = self.run["date"]
        specs = []
        for number, (part, info, shots) in enumerate(zip(story.parts, listing.parts, self.state["shots"], strict=True), 1):
            specs.append(PartSpec(
                part_key=f"SER-{date}_{slug}_P{number}", series_id=f"SER-{date}_{slug}", series_title=story.series_title,
                part_number=number, total_parts=PARTS,
                part_label=f"PART {number}/{PARTS}" + (" FINALE" if number == PARTS else ""),
                title=part_title(info.title, number), hook=part.hook, topic=story.topic, core_message=story.core_message,
                hook_type=story.hook_type, emotion=story.emotion, share_with=story.share_with, expectation=story.expectation, payoff=story.payoff,
                moral_line=part.moral_line, characters=story.characters, dialogue=[Line(**d.model_dump()) for d in part.dialogue],
                shots=shots, description=clean(info.description), hashtags=hashtags(info.hashtags),
                filename=f"{date}_{slug}_p{number}of{PARTS}.mp4",
            ))
        return specs

    # --- production workers ---

    async def render(self) -> None:
        folder = self.settings.root / "series" / self.specs()[0].series_id
        for spec in self.specs():
            row = self.db.one("SELECT * FROM videos WHERE part_key = ?", spec.part_key)
            result = json.loads(row["result"])
            if result and Path(result["video_path"]).is_file():
                continue

            def emit(worker: str, status: str, message: str, part=spec.part_number) -> None:
                text = f"{message}, part {part} of {PARTS}"
                if status == "warn":
                    self.db.event(worker, text, "warn")
                    return
                self.db.crew(worker, status, text)
                if status == "done":
                    self.db.event(worker, text)

            made: RenderResult = await asyncio.to_thread(render_part, spec, folder, self.settings, emit)
            self.db.update("videos", "part_key", spec.part_key, result=made.model_dump_json(), status="Rendered")

    async def upload(self) -> None:
        # Both parts are rendered before the first upload, so the channel never gets half a story.
        for spec in self.specs():
            self.db.crew("uploader", "working", f"Uploading part {spec.part_number} of {PARTS}")
            await asyncio.to_thread(self.youtube.upload, self.db, spec)
        self.done("uploader", "Demo run, nothing was uploaded" if self.settings.demo
                  else f"Both parts are on YouTube as {self.settings.youtube_privacy}")

    def done(self, agent: str, message: str) -> None:
        self.db.crew(agent, "done", message)
        self.db.event(agent, message)


STORY_RULES = (
    f"Production rules: exactly {PARTS} parts with 5 or 6 dialogue turns each, two characters, at most 14 words per turn. "
    "The hook is the first dialogue turn of its part. `line` is Devanagari Hindi with numbers and English words spelled in Devanagari, `display` is the same line in Latin script. `speaker` is a character key in uppercase or NARRATOR. "
    "`emotion` is how the voice says that line, so it must fit the words. Let each part move through at least three emotions, and keep neutral for plain facts. "
    "The voice follows punctuation: end questions with ? and outbursts with !, and put a comma where the speaker would catch a breath. "
    "Each speaker keeps one voice_role in both parts and no two speakers share one. "
    "Series title at most 34 characters, in Latin script."
)
