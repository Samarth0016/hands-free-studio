"""Checks the new version on this computer. It uses none of the free Gemini requests and sends nothing to YouTube."""
import time
from concurrent.futures import ThreadPoolExecutor

from app import example, sources
from app.config import get_settings
from app.media import reel, stage
from app.youtube import YouTube

settings = get_settings()
print("demo:", settings.demo, "| uploads:", settings.youtube_privacy, "| models:", settings.gemini_models)
print("renderer:", "Mesa" if stage.renderer()[0] == stage.MESA else "inside Chromium", "| browsers:", stage.workers())
print("Wikipedia:", [(a["title"], len(a["text"])) for a in sources.look_up("track ballast", "Why are there stones under railway tracks?")])
try:
    print("handle on the reels:", YouTube(settings).handle())
except Exception as error:
    print("handle on the reels: no answer,", type(error).__name__)

timeline = reel.timeline([(b.line, b.display) for b in example.SCRIPT.beats], example.WORDS, example.SECONDS, "@SochaKabhi3D")
scenes = dict(enumerate(example.SCENES))


def film(beat: int) -> list[float]:
    first, times = round(timeline["beats"][beat]["start"] * 30), []
    with stage._page(timeline, scenes, f"mode=film&width=1080&beats={beat}&from={first}&to={first + 16}", 180) as messages:
        for kind, _ in messages:
            if kind == "frame":
                times.append(time.time())
    return times


lanes = [1, 3, 4, 7, 0, 2, 5, 6][:stage.workers()]
with ThreadPoolExecutor(len(lanes)) as pool:
    seen = list(pool.map(film, lanes))
begin, end = max(t[0] for t in seen), min(t[-1] for t in seen)
speed = sum(begin < t <= end for times in seen for t in times) / max(0.1, end - begin)
print(f"filming: {speed:.1f} pictures a second with {len(lanes)} browsers, so about {1100 / max(0.1, speed) / 60:.0f} minutes for a reel")
