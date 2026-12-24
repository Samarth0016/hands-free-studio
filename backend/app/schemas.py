"""Shapes the agents must return. Enforced by the API's structured outputs, not by the editable prompts."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

HookType = Literal["question", "direct_claim", "relatable_moment", "contrarian"]
Mood = Literal["curious", "tense", "wonder"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- analyst ---
class Lessons(Strict):
    what_works: list[str]
    what_to_avoid: list[str]
    next_experiment: str


# --- scout ---
class Idea(Strict):
    question: str = Field(description="The why-question in one short Hinglish sentence, the way a friend would ask it")
    wrong_guess: str = Field(description="What most people believe the reason is")
    answer: str = Field(description="The real reason, in one plain English sentence")
    surprise: str = Field(description="The one fact a viewer will repeat to somebody else")
    picture: str = Field(description="The 3D picture that makes the reason visible")
    search: str = Field(description="Two to four English words that find it in an encyclopedia, for example: railway track ballast")
    share_with: str = Field(description="The specific person a viewer would send this to")


class Scouting(Strict):
    ideas: list[Idea]


# --- writer ---
class Beat(Strict):
    line: str = Field(description="What the narrator says: Hindi in Devanagari, with numbers and English words spelled out in Devanagari")
    display: str = Field(description="Exactly the same words in Hinglish (Latin script) for the captions. Numbers may be digits here")
    picture: str = Field(description="English: what we see and what changes in it while this is said")


class Script(Strict):
    # The plan comes first, so the model settles it before it writes a line.
    question: str = Field(description="The why-question in Hinglish")
    wrong_guess: str = Field(description="What the viewer believes until the payoff")
    answer: str = Field(description="The real reason, in one plain English sentence")
    surprise: str = Field(description="The one fact a viewer will repeat to somebody else")
    share_with: str = Field(description="The specific person a viewer would send this to, and why")
    hook_options: list[str] = Field(description="Three different Hinglish openings for this reel")
    hook_type: HookType = Field(description="The kind of opening that was chosen")
    title: str = Field(description="A name for the reel in Latin script, at most 34 characters")
    mood: Mood = Field(description="The mood of the music")
    beats: list[Beat] = Field(description="Six to nine beats")


# --- critic ---
class Mistake(Strict):
    beat: int
    claim: str = Field(description="What the script says there, in a few English words")
    truth: str = Field(description="What is right instead")
    misleads: bool = Field(description="True if viewers would believe something untrue afterwards. False if it is only rounded, loose, simplified or could be misheard")


class Verdict(Strict):
    draft: int = Field(description="Number of the draft being scored, from 0")
    mistakes: list[Mistake] = Field(description="What is wrong with the facts. Empty when all of it is right")
    hook: float = Field(description="0 to 10")
    clarity: float = Field(description="0 to 10")
    surprise: float = Field(description="0 to 10")
    pictures: float = Field(description="0 to 10")
    hindi: float = Field(description="0 to 10")
    sharing: float = Field(description="0 to 10")
    safe_to_publish: bool = Field(description="False if it is hateful, sexual or gory, teaches something dangerous, gives medical advice, or copies existing work")
    strengths: str
    fixes: list[str] = Field(description="Concrete changes that would raise the score, weakest point first")

    @property
    def marks(self) -> dict[str, float]:
        return {k: min(10.0, max(0.0, getattr(self, k))) for k in ("hook", "clarity", "surprise", "pictures", "hindi", "sharing")}

    @property
    def score(self) -> float:
        """The average, pulled down by the weakest point: one bad link loses the viewer."""
        marks = self.marks.values()
        return round(0.7 * sum(marks) / len(marks) + 0.3 * min(marks), 1)

    @property
    def wrong(self) -> list[Mistake]:
        """What can't stay in a reel. Everything else is a note for the writer."""
        return [m for m in self.mistakes if m.misleads]


class Review(Strict):
    verdicts: list[Verdict]


# --- director ---
class Scene(Strict):
    beat: int = Field(description="Number of the beat, from 1")
    idea: str = Field(description="One English sentence: what we see, what moves, and how it shows the reason")
    code: str = Field(description="The body of function (b, K, P, THREE), as described in the guide")


class Scenes(Strict):
    scenes: list[Scene]


# --- publisher ---
class Listing(Strict):
    title: str
    description: str
    hashtags: list[str]


# --- a finished reel, as it is kept in the database ---
class Reel(BaseModel):
    part_key: str  # its name in the database and on the page
    series_title: str
    part_label: str = ""  # the two-part stories of the first weeks had one
    title: str
    hook: str
    hook_type: str
    topic: str
    core_message: str
    surprise: str
    share_with: str
    words: str  # what is said, as the captions show it
    sources: list[str]
    description: str
    hashtags: str
    filename: str
    manual: bool = False


class Rendered(BaseModel):
    video_path: str
    poster_path: str
    duration: float
    speaker: str
