"""How far a reel is and how long it still takes. The page shows it, and every finished reel makes the next estimate better."""
import math
from datetime import UTC, datetime

from .db import now_iso

# The steps of a reel, who does them, and the seconds they usually take until this computer has shown its own pace.
STEPS = {
    "question": (("scout",), 90),
    "script": (("writer", "critic"), 270),
    "voice": (("voice",), 60),
    "scenes": (("director", "publisher"), 330),
    "filming": (("camera",), 720),
    "finish": (("editor", "uploader"), 90),
}
STEP_OF = {member: step for step, (members, _) in STEPS.items() for member in members}


def seconds(clock: dict) -> float:
    """How long the work on the present step has taken."""
    since = clock["since"]
    return clock["spent"] + ((datetime.now(UTC) - datetime.fromisoformat(since)).total_seconds() if since else 0)


def start(clock: dict, step: str) -> dict:
    """The clock when a step begins, or goes on after a break."""
    if step in clock.get("took", {}):  # finished long ago, and only looked at again after the break
        return clock
    if clock.get("step") == step:
        return clock if clock["since"] else {**clock, "since": now_iso()}
    took = {**clock["took"], clock["step"]: seconds(clock)} if clock else {}
    return {"step": step, "spent": 0, "since": now_iso(), "took": took, "broken": clock.get("broken", False)}


def stop(clock: dict, count: bool = True) -> dict:
    """The clock during a break. After a crash nobody knows when the break began, so the time since then does not count."""
    return {**clock, "spent": seconds(clock) if count else clock["spent"], "since": None, "broken": True} if clock else clock


def estimate(clock: dict, took: dict, filmed: float) -> tuple[int, int]:
    """Percent done and minutes left. `took` says what the steps of the last reel took, `filmed` is the share of the pictures that exist."""
    if not clock:
        clock = {"step": "question", "spent": 0, "since": None}
    usual = {step: took.get(step, seconds_) for step, (_, seconds_) in STEPS.items()}
    names = list(usual)
    here, spent, expected = names.index(clock["step"]), seconds(clock), usual[clock["step"]]
    if clock["step"] == "filming" and filmed > 0.05:
        share, left = filmed, spent / filmed * (1 - filmed)
    else:
        share, left = min(spent / expected, 0.9), max(expected - spent, expected / 10)
    before, after = sum(usual[n] for n in names[:here]), sum(usual[n] for n in names[here + 1:])
    return round(100 * (before + share * expected) / (before + expected + after)), max(1, math.ceil((left + after) / 60))
