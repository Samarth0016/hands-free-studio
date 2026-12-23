"""Puts a reel together: first the timeline that every scene follows, at the end the finished video."""
from pathlib import Path

from ..config import Settings
from . import captions, ffmpeg, files, mix
from .ffmpeg import MediaError
from .stage import FPS

SIZE = (1080, 1920)
LEAD = 0.12  # a new scene starts this long before its first word


def timeline(lines: list[tuple[str, str]], times: list[list[tuple[float, float]]], duration: float, handle: str) -> dict:
    """What the stage needs to know. lines are the spoken and the shown text of each beat, times those of its spoken words."""
    edges = [0.0]
    for before, after in zip(times, times[1:], strict=False):
        cut = min(max(after[0][0] - LEAD, before[-1][1]), after[0][0])
        edges.append(round(cut * FPS) / FPS)
    edges.append(round(duration * FPS) / FPS)
    beats = [{"start": round(a, 4), "end": round(b, 4)} for a, b in zip(edges, edges[1:], strict=False)]
    shown = [caption for (line, display), spoken, beat in zip(lines, times, beats, strict=True)
             for caption in captions.captions(captions.timed(line, display, spoken), beat["end"])]
    return {"duration": beats[-1]["end"], "handle": handle, "world": {}, "beats": beats, "captions": shown}


def without(reel: dict, lost: set[int]) -> tuple[dict, list[int]]:
    """Beats that have no scene are given to the scene before them. Gives the new reel, and for each beat left its old number."""
    kept = [i for i in range(len(reel["beats"])) if i not in lost]
    if not kept:
        raise MediaError("Not one scene could be drawn")
    starts = [0.0, *(reel["beats"][i]["start"] for i in kept[1:])]
    ends = [*starts[1:], reel["duration"]]
    return {**reel, "beats": [{"start": a, "end": b} for a, b in zip(starts, ends, strict=True)]}, kept


def finish(reel: dict, clips: list[Path], sounds: list[list[dict]], voice: Path, mood: str, folder: Path, video: Path, poster: Path, settings: Settings) -> float:
    """Join the silent clips, put the sound under them, and look the result over. Gives its length in seconds."""
    sound = folder / "sound.wav"
    key = files.key_of(reel["beats"], sounds, mood, files.stored_key(voice))
    if not files.is_current(sound, key):
        with files.replacing(sound, key) as temp:
            mix.soundtrack(voice, reel["beats"], sounds, mood, temp, settings)
    listing = folder / "clips.txt"
    listing.write_text("".join(f"file '{clip.name}'\n" for clip in clips))
    with files.replacing(video) as temp:
        ffmpeg.run(["-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(sound), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-t", f"{reel['duration']:.3f}", "-movflags", "+faststart", str(temp)], settings.ffmpeg_timeout_seconds)
        duration = _look_over(temp, reel["duration"], settings)
    with files.replacing(poster) as temp:
        first = reel["beats"][0]["end"]
        ffmpeg.run(["-ss", f"{min(first * 0.6, 1.5):.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(temp)], settings.ffmpeg_timeout_seconds)
    return duration


def _look_over(path: Path, expected: float, settings: Settings) -> float:
    info = ffmpeg.probe(path, settings.ffmpeg_timeout_seconds)
    video, audio = ffmpeg.stream(info, "video"), ffmpeg.stream(info, "audio")
    if not video or not audio:
        raise MediaError("The finished video is missing its picture or its sound")
    found = (video["width"], video["height"], video["codec_name"], video["pix_fmt"], audio["codec_name"], video["avg_frame_rate"])
    if found != (*SIZE, "h264", "yuv420p", "aac", f"{FPS}/1"):
        raise MediaError(f"The finished video has the wrong format: {found}")
    lengths = [float(x.get("duration", 0)) for x in (info["format"], video, audio)]
    if any(abs(length - expected) > 0.25 for length in lengths):
        raise MediaError(f"The finished video should last {expected:.1f}s, but picture and sound last {lengths[1]:.1f}s and {lengths[2]:.1f}s")
    return lengths[0]
