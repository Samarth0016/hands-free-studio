"""Shapes the agents must return. Enforced by the API's structured outputs, not by the editable prompts."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

VoiceRole = Literal["narrator", "male", "hero", "female", "heroine", "spirit", "villain", "elder", "mystery_female", "spirit_female"]
Emotion = Literal[
    "neutral", "calm", "suspense", "mystery", "whisper", "sad", "emotional", "shocked", "twist",
    "angry", "excited", "scared", "hopeful", "realization", "resolved",
]
CameraMood = Literal["punch_in", "dolly_in", "pull_out", "tilt_up", "pan_reveal", "drift", "shake_impact"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- analyst ---
class Lessons(Strict):
    what_works: list[str]
    what_to_avoid: list[str]
    next_experiment: str


# --- scout ---
class Angle(Strict):
    premise: str = Field(description="Original one or two sentence story premise")
    human_truth: str
    setting: str
    vibe: str


class Scouting(Strict):
    angles: list[Angle]


# --- writer ---
class Character(Strict):
    key: str = Field(description="lowercase first name, for example aarav")
    appearance: str = Field(description="Fixed 3D look: age, skin, hair, outfit colors, prop")


class Line(Strict):
    speaker: str = Field(description="Character key in uppercase, or NARRATOR")
    voice_role: VoiceRole
    emotion: Emotion
    line: str = Field(description="Devanagari Hindi, numbers spelled as words")
    display: str = Field(description="The same line in Hinglish (Latin script)")


class StoryPart(Strict):
    hook: str
    moral_line: str
    dialogue: list[Line]


class Story(Strict):
    series_title: str
    topic: str
    core_message: str
    characters: list[Character]
    parts: list[StoryPart] = Field(description="Exactly two parts")


# --- critic ---
class Verdict(Strict):
    story_index: int = Field(description="Index of the story being scored, from 0")
    score: float = Field(description="0 to 10")
    safe_to_publish: bool = Field(description="False if hateful, sexual, gory, shows self-harm, or copies existing work")
    strengths: str
    fixes: list[str] = Field(description="Concrete changes that would raise the score")


class Review(Strict):
    verdicts: list[Verdict]


# --- director ---
class Shot(Strict):
    turn_index: int
    ref_chars: list[str]
    image_prompt: str
    motion_prompt: str
    camera_mood: CameraMood


class ShotList(Strict):
    shots: list[Shot]


# --- publisher ---
class PartListing(Strict):
    title: str
    description: str
    hashtags: list[str]


class Listing(Strict):
    parts: list[PartListing]


# --- handed to the renderer ---
class PartSpec(BaseModel):
    part_key: str
    series_id: str
    series_title: str
    part_number: int
    total_parts: int
    part_label: str  # "PART 1/2" or "PART 2/2 FINALE"
    title: str
    hook: str
    topic: str
    core_message: str
    moral_line: str
    characters: list[Character]
    dialogue: list[Line]
    shots: list[Shot]  # exactly one per dialogue line, same order
    description: str
    hashtags: str
    filename: str


class RenderResult(BaseModel):
    video_path: str
    poster_path: str
    duration: float
    visual_source: str  # for example "flux-2" or "demo"
    animated_shots: int = 0
