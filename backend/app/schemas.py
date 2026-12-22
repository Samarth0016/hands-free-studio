"""Shapes the agents must return. Enforced by the API's structured outputs, not by the editable prompts."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

VoiceRole = Literal["narrator", "male", "hero", "female", "heroine", "spirit", "villain", "elder", "mystery_female", "spirit_female"]
Emotion = Literal[
    "neutral", "calm", "suspense", "mystery", "whisper", "sad", "emotional", "shocked", "twist",
    "angry", "excited", "scared", "hopeful", "realization", "resolved",
]
HookType = Literal["direct_claim", "relatable_moment", "contrarian", "question", "mid_crisis"]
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
    premise: str = Field(description="Original story premise in one plain sentence")
    human_truth: str
    expectation: str = Field(description="What the viewer will assume is going on")
    payoff: str = Field(description="What is really going on")
    emotion: str = Field(description="The one feeling the viewer leaves with, in one or two words")
    share_with: str = Field(description="The specific person a viewer would send this to")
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
    # The plan comes first, so the model settles it before it writes any dialogue.
    expectation: str = Field(description="What the viewer assumes until the payoff")
    payoff: str = Field(description="What turns out to be true instead")
    emotion: str = Field(description="The one feeling the viewer leaves with, in one or two words")
    share_with: str = Field(description="The specific person a viewer would send this to, and why")
    hook_options: list[str] = Field(description="Three different Hinglish openings for this story")
    hook_type: HookType = Field(description="The kind of opening that was chosen")
    series_title: str
    topic: str
    core_message: str
    characters: list[Character]
    parts: list[StoryPart] = Field(description="Exactly two parts")


# --- critic ---
class Verdict(Strict):
    story_index: int = Field(description="Index of the story being scored, from 0")
    hook: float = Field(description="0 to 10")
    payoff: float = Field(description="0 to 10")
    progress: float = Field(description="0 to 10")
    heart: float = Field(description="0 to 10")
    hindi: float = Field(description="0 to 10")
    sharing: float = Field(description="0 to 10")
    safe_to_publish: bool = Field(description="False if hateful, sexual, gory, shows self-harm, or copies existing work")
    strengths: str
    fixes: list[str] = Field(description="Concrete changes that would raise the score, weakest point first")

    @property
    def marks(self) -> dict[str, float]:
        return {k: min(10.0, max(0.0, getattr(self, k))) for k in ("hook", "payoff", "progress", "heart", "hindi", "sharing")}

    @property
    def score(self) -> float:
        """The average, pulled down by the weakest point: one bad link loses the viewer."""
        marks = self.marks.values()
        return round(0.7 * sum(marks) / len(marks) + 0.3 * min(marks), 1)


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
    hook_type: str = ""
    emotion: str = ""
    share_with: str = ""
    expectation: str = ""
    payoff: str = ""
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
