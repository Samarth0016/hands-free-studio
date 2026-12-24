"""Shapes the agents must return. Enforced by the API's structured outputs, not by the editable prompts."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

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


class Theme(Strict):
    """What a series of reels is about."""
    name: str = Field(description="The name of the series in easy Hinglish, two to four words in Latin script, such as Train Ke Raaz")
    theme: str = Field(description="What belongs to it, in English: the world it is about, then eight to twelve different corners of it")


# --- writer ---
class Beat(Strict):
    line: str = Field(description="What the narrator says: Hindi in Devanagari, with numbers and English words spelled out in Devanagari")
    display: str = Field(description="Exactly the same words in Hinglish (Latin script) for the captions. Numbers may be digits here")
    picture: str = Field(description="English: what we see and what changes in it while this is said")
    things: list[str] = Field(description="The one to three solid things in this picture that have to look right, the main one first, each in one to three plain English words that find a "
                              "3D model of it: steam locomotive, human heart, banyan tree. Name the whole thing: elephant, not elephant ear. A second word for the same thing comes after "
                              "a slash: auto rickshaw / tuk tuk. Empty when nothing fits")

    @model_validator(mode="before")
    @classmethod
    def _older(cls, data: object) -> object:
        """Scripts that were written before there were models."""
        return {"things": []} | data if isinstance(data, dict) else data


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


class Built(Strict):
    name: str = Field(description="One to three English words in small letters with hyphens between them, for example hand-pump")
    code: str = Field(description="The body of function (K, P, THREE) that returns the thing, as described in the guide")


class Scenes(Strict):
    built: list[Built] = Field(description="Things that you build yourself. The scenes get them with P.model(name). Empty when the models and the ready-made things are enough")
    scenes: list[Scene]


class Thing(BaseModel):
    """A 3D thing that the scenes get by name: a model from the free library, or one that the director has built."""
    id: str
    name: str
    about: str = ""  # what it shows, for a model
    wanted: str = ""  # the words it was found with
    uid: str = ""  # of a model: its name in the library
    folder: int = 0
    author: str = ""
    licence: str = ""
    code: str = ""  # of a thing that the director has built
    how: dict = {}  # the size and the turn that a scene gave it
    size: list[float] = []  # width, height and length
    clips: list[dict] = []
    parts: list[str] = []
    uses: int = 0  # in how many reels it was
    always: bool = False  # it belongs to the starter set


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
    series: str = ""
    episode: int = 0  # its number in the series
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
