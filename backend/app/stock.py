"""The starter set: things that reels need again and again. They are always there, in their real size and facing the right way.

Some are built in code, one file each in stage/stock. The others are models of the free library that were chosen by hand and are listed in
stage/stock/models.tsv. Their files are fetched once and then stay on the disk.
"""
import functools
from pathlib import Path

from .media import models
from .schemas import Thing

FOLDER = Path(__file__).parent / "stage" / "stock"
BEST = 6.0  # they come before everything else that is found for a word
# Simple shapes of the toolbox that have a better looking model in the starter set.
REPLACED = set("elephant animal bird car bus truck auto bicycle train pylon plane ship rocket fridge phone hand foot heart brain eye cricketball bat".split())


def _number(text: str) -> float | int:
    return int(text) if text.lstrip("-").isdigit() else float(text)


def _pairs(text: str, between: str) -> list[list[str]]:
    return [pair.rsplit(between, 1) for pair in text.split(", " if between == " " else " ") if pair]


@functools.cache
def _models() -> list[tuple[str, list[str], Thing]]:
    """The models from the library: their group, the words they are found with, and the thing."""
    group, found = "", []
    for line in (FOLDER / "models.tsv").read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            group = line[2:]
            continue
        name, words, how, size, moves, uid, number, licence, author, title = line.split("\t")
        found.append((group, words.split(", "), Thing(
            id=name, name=title, uid=uid, folder=int(number), author=author, licence=licence, always=True, how={k: _number(v) for k, v in _pairs(how, "=")},
            size=[_number(s) for s in size.split("x")], clips=[{"name": clip, "seconds": _number(seconds)} for clip, seconds in _pairs(moves, " ")])))
    return found


@functools.cache
def _built() -> list[tuple[list[str], Thing]]:
    """What is built in code. The first line of each file says what it is called and what it is."""
    found = []
    for path in sorted(FOLDER.glob("*.js")):
        code = path.read_text(encoding="utf-8")
        words, about = code.split("\n", 1)[0].removeprefix("// ").split(": ", 1)
        found.append((words.split(" / "), Thing(id=path.stem, name=path.stem.replace("-", " "), about=about, code=code, always=True)))
    return found


def things() -> list[Thing]:
    return [t for _, _, t in _models()] + [t for _, t in _built()]


def found() -> list[models.Found]:
    """A line for each word of each thing, for the search."""
    named = [(words, t) for _, words, t in _models()] + _built()
    return [models.Found(t.uid, t.folder, word, word, "", word, t.author, t.licence, len(t.clips), BEST, t.id)
            for words, t in named for word in dict.fromkeys([t.id.replace("-", " "), *words])]


def names() -> str:
    """For the agents who plan a reel: what is there already."""
    built = ", ".join(f"{t.name} ({t.about.split(',')[0].split(':')[0].split('. ')[0]})" for _, t in _built())
    return f"{built}. Also {', '.join(t.id.replace('-', ' ') for _, _, t in _models())}"


def guide(here: set[str] | None = None) -> str:
    """For the director. When the library can't be reached, `here` says which files are on the disk."""
    groups: dict[str, list[str]] = {}
    for group, _, thing in _models():
        if here is None or thing.id in here:
            groups.setdefault(group, []).append(f"`{thing.id}`" + "*" * bool(thing.clips))
    return "\n".join([*(f"- `{t.id}`: {t.about}" for _, t in _built()), "", *(f"- {group}: {' '.join(ids)}" for group, ids in groups.items())])
