"""Editor worker: one encoded segment per shot, rendered in parallel, then joined without re-encoding."""
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageOps

from ..config import Settings
from ..schemas import CameraMood, PartSpec
from . import ffmpeg, files
from .captions import H, W, ShotClock, shot_subtitles
from .ffmpeg import MediaError
from .voices import SHOCK_EMOTIONS, AudioTrack

Emit = Callable[[str, str, str], None]

FPS = 30
VERSION = 1  # raise it when the look changes, so old segments are not reused
GRADE = "eq=contrast=1.06:saturation=1.13:gamma=1.02,colorbalance=rs=-0.03:bs=0.05:rh=0.04:bh=-0.04"
# JPEG pixels arrive as bt601; without this conversion the bt709 tag below would shift every hue on playback.
TO_VIDEO = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-profile:v", "high", "-level:v", "4.1", "-pix_fmt", "yuv420p",
        "-g", "60", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-video_track_timescale", "30000"]


@dataclass(frozen=True)
class Cut:
    first: int  # frame numbers in the finished video
    frames: int


def plan_cuts(audio: AudioTrack) -> list[Cut]:
    """Cut just before each line starts; the last shot runs to the end under the quote card."""
    total = round(audio.duration * FPS)
    starts = [0] + [round((line.start - 0.07) * FPS) for line in audio.lines[1:]]
    return [Cut(a, b - a) for a, b in zip(starts, [*starts[1:], total], strict=True)]


# --- camera ---
def camera(mood: CameraMood, frames: int, shock: bool, direction: int) -> str:
    """The perspective filter samples between pixels, so slow moves stay smooth where zoompan would step."""
    p = f"min(on/{max(1, frames - 1)},1)"
    ease = f"(0.35*{p}+0.65*{p}*{p}*(3-2*{p}))"
    t = f"(on/{FPS})"
    snap = f"(1-exp(-7*{t}))"
    x, y, yaw, pitch = "0", "0", "0", "0"
    if mood == "punch_in":
        zoom = f"(1.07+0.13*{snap}+0.06*{ease})"
        yaw = f"({0.02 * direction}*{ease})"
    elif mood == "dolly_in":
        zoom, pitch = f"(1.06+0.17*{ease})", f"(0.025*{ease})"
    elif mood == "pull_out":
        zoom, pitch = f"(1.26-0.18*{ease})", f"(0.02*(1-{ease}))"
    elif mood == "tilt_up":
        zoom, y, pitch = "1.19", f"(0.07-0.14*{ease})", f"(0.03-0.06*{ease})"
    elif mood == "pan_reveal":
        zoom, x, yaw = "1.21", f"({direction}*(0.07-0.14*{ease}))", f"({direction}*(0.03-0.06*{ease}))"
    elif mood == "shake_impact":
        zoom = f"(1.15+0.05*{ease})"
    else:
        zoom, x, yaw = f"(1.11+0.05*{ease})", f"({direction}*(0.022-0.044*{ease}))", f"({direction}*(0.018-0.036*{ease}))"
    if mood == "shake_impact" or shock:
        size = 0.02 if mood == "shake_impact" else 0.011
        x = f"({x}+{size}*exp(-4.5*{t})*sin(57*{t}))"
        y = f"({y}+{size * 0.6:.4f}*exp(-4.5*{t})*sin(71*{t}+1))"
    corners = []
    for corner, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        half_w = f"(1{-sy:+d}*{pitch})/(2*{zoom})"
        half_h = f"(1{-sx:+d}*{yaw})/(2*{zoom})"
        corners.append(f"x{corner}='W*clip(0.5+{x}{sx:+d}*{half_w},0,1)':y{corner}='H*clip(0.5+{y}{sy:+d}*{half_h},0,1)'")
    return "perspective=" + ":".join(corners) + ":interpolation=cubic:sense=source:eval=frame"


# --- overlays ---
def _shade(path: Path) -> None:
    """Vignette and text scrims in one picture: far cheaper per frame than the vignette filter."""
    y, x = np.linspace(-1, 1, H)[:, None], np.linspace(-1, 1, W)[None]
    row = np.arange(H)[:, None]
    vignette = np.clip((x**2 * 0.75 + y**2 * 0.75) - 0.42, 0, 1) * 0.55
    top = np.clip(1 - row / 430, 0, 1) ** 1.2 * 0.62
    bottom = np.clip((row - 1080) / 420, 0, 1) ** 1.3 * 0.5
    alpha = 1 - (1 - vignette) * (1 - top) * (1 - bottom)
    noise = np.random.default_rng(3).uniform(-0.5, 0.5, (H, W))  # hides banding in the gradients
    rgba = np.zeros((H, W, 4), np.uint8)
    rgba[..., 3] = np.clip(alpha * 255 + noise, 0, 255)
    Image.fromarray(rgba).save(path, compress_level=1)


DUST = (W + 160, H + 480)


def _dust(path: Path) -> None:
    """Soft out-of-focus specks close to the lens; they drift against the picture and give it depth."""
    rng = np.random.default_rng(11)
    width, height = DUST[0] // 2, DUST[1] // 2
    alpha = np.zeros((height, width), np.float32)
    for _ in range(46):
        radius = int(rng.choice([2, 3, 4, 6, 11, 17], p=[0.3, 0.25, 0.2, 0.13, 0.08, 0.04]))
        cx, cy = rng.integers(radius * 2, width - radius * 2), rng.integers(radius * 2, height - radius * 2)
        dy, dx = np.mgrid[-2 * radius: 2 * radius, -2 * radius: 2 * radius]
        speck = np.exp(-((dx**2 + dy**2) / radius**2) ** 1.6) * (0.5 if radius < 6 else 0.15) * rng.uniform(0.5, 1)
        area = alpha[cy - 2 * radius: cy + 2 * radius, cx - 2 * radius: cx + 2 * radius]
        np.maximum(area, speck, out=area)
    rgba = np.zeros((height, width, 4), np.uint8)
    rgba[..., :3] = (255, 226, 176)
    rgba[..., 3] = alpha * 255
    Image.fromarray(rgba).resize(DUST, Image.Resampling.BICUBIC).save(path, compress_level=1)


# --- segments ---
def _clip_filters(clip: Path, frames: int, settings: Settings) -> str:
    """Fit a clip to the line: change its speed a little, then hold the last frame for what is still missing."""
    info = ffmpeg.probe(clip, settings.ffmpeg_timeout_seconds)
    video = ffmpeg.stream(info, "video") or {}
    length = float(video.get("duration") or info["format"]["duration"])
    speed = min(1.4, max(0.9, frames / FPS / length))
    # `framerate` changes the time base and tpad then stamps its copies wrongly, hence the second setpts.
    return (
        f"setpts={speed:.4f}*(PTS-STARTPTS),framerate=fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={W}:{H},setsar=1,{GRADE},{TO_VIDEO},unsharp=5:5:0.5,tpad=stop_mode=clone:stop={frames},setpts=N/{FPS}/TB"
    )


def _render_segment(part: PartSpec, index: int, cut: Cut, still: Path, clip: Path | None, work: Path, target: Path,
                    clock: ShotClock, settings: Settings) -> None:
    line, shot = part.dialogue[index], part.shots[index]
    shock = line.emotion in SHOCK_EMOTIONS
    direction = 1 if index % 2 == 0 else -1
    subtitles = work / f"shot_{index}.ass"
    subtitles.write_text(shot_subtitles(part, index, clock), encoding="utf-8")
    if clip:
        source = _clip_filters(clip, cut.frames, settings)
        mood: CameraMood = shot.camera_mood if shot.camera_mood in ("punch_in", "shake_impact") else "drift"
    else:
        source = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1,{GRADE},{TO_VIDEO},"
            f"unsharp=5:5:0.6,loop=loop=-1:size=1,setpts=N/{FPS}/TB"
        )
        mood = shot.camera_mood
    drift = f"-80+{direction}*(40-{22}*t)"
    flash = "fade=type=in:start_frame=0:nb_frames=8:color=white," if shock else ""
    graph = (
        f"[0:v]{source},{camera(mood, cut.frames, shock, direction)}[view];"
        f"[view][1:v]overlay=x='max(-160,min(0,{drift}))':y='max(-480,-20-30*t)':format=yuv420[deep];"
        f"[deep][2:v]overlay=0:0:format=yuv420,{flash}ass={subtitles.name},format=yuv420p,trim=end_frame={cut.frames}[out]"
    )
    # Bare file names inside the graph: a path with a colon, comma or quote would need several layers of escaping.
    ffmpeg.run(
        [*(["-framerate", str(FPS)] if clip is None else []), "-i", str(clip or still), "-i", "dust.png", "-i", "shade.png",
         "-filter_complex_threads", "1", "-filter_complex", graph, "-map", "[out]", "-an", "-r", str(FPS), "-frames:v", str(cut.frames),
         *X264, "-threads", "2", target.name],
        settings.ffmpeg_timeout_seconds, cwd=work,
    )
    made = ffmpeg.stream(ffmpeg.probe(target, settings.ffmpeg_timeout_seconds), "video")
    if not made or int(made.get("nb_frames", 0)) != cut.frames:
        raise MediaError(f"Shot {index + 1} came out with {made and made.get('nb_frames')} frames instead of {cut.frames}")


def _clock(cut: Cut, index: int, audio: AudioTrack, has_card: bool) -> ShotClock:
    offset, length = cut.first / FPS, cut.frames / FPS
    line = audio.lines[index]
    last = index == len(audio.lines) - 1
    speech_end = line.end - offset
    return ShotClock(
        speech_start=line.start - offset, speech_end=speech_end,
        captions_end=min(length, speech_end + 0.25) if last else length,
        length=length, offset=offset, total=audio.duration,
        card_start=speech_end + 0.25 if last and has_card else None,
    )


def _poster(part: PartSpec, stills: list[Path], target: Path) -> None:
    strong = [i for i, line in enumerate(part.dialogue) if line.emotion in SHOCK_EMOTIONS]
    image = ImageOps.fit(Image.open(stills[strong[0] if strong else 0]).convert("RGB"), (W, H), Image.Resampling.LANCZOS, centering=(0.5, 0.4))
    image = ImageEnhance.Color(ImageEnhance.Contrast(image).enhance(1.08)).enhance(1.15)
    y, x = np.linspace(-1, 1, H)[:, None], np.linspace(-1, 1, W)[None]
    light = 1 - np.clip(x**2 * 0.6 + y**2 * 0.6 - 0.4, 0, 1) * 0.6
    Image.fromarray((np.asarray(image) * light[..., None]).astype(np.uint8)).save(target, "JPEG", quality=92)


def edit_part(part: PartSpec, stills: list[Path], clips: list[Path | None], audio: AudioTrack, work: Path, video: Path,
              poster: Path, settings: Settings, emit: Emit) -> None:
    total = len(stills)
    cuts = plan_cuts(audio)
    for name, make in (("shade.png", _shade), ("dust.png", _dust)):
        if not files.is_current(work / name, str(VERSION)):
            with files.replacing(work / name, str(VERSION)) as temp:
                make(temp)

    segments = [work / f"seg_{i}.mp4" for i in range(total)]
    clocks = [_clock(cuts[i], i, audio, bool(part.moral_line.strip())) for i in range(total)]
    keys = [
        files.key_of(VERSION, cuts[i].frames, part.shots[i].camera_mood, part.dialogue[i].emotion, i % 2,
                     files.stored_key(stills[i]), files.stored_key(clips[i]) if clips[i] else "",
                     shot_subtitles(part, i, clocks[i]))
        for i in range(total)
    ]

    def render(index: int) -> None:
        with files.replacing(segments[index], keys[index]) as temp:
            _render_segment(part, index, cuts[index], stills[index], clips[index], work, temp, clocks[index], settings)

    todo = [i for i in range(total) if not files.is_current(segments[i], keys[i])]
    finished = total - len(todo)
    if todo:
        emit("editor", "working", f"Editing shot {finished + 1} of {total}")
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        # Longest first, so one long shot does not start last and run alone.
        jobs = [pool.submit(render, i) for i in sorted(todo, key=lambda i: -cuts[i].frames)]
        try:
            for job in as_completed(jobs):
                job.result()
                finished += 1
                if finished < total:
                    emit("editor", "working", f"Editing shot {finished + 1} of {total}")
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            raise

    emit("editor", "working", "Joining the shots and sound")
    listing = work / "segments.txt"
    listing.write_text("".join(f"file '{s.name}'\n" for s in segments))
    with files.replacing(video) as temp:
        ffmpeg.run(
            ["-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(audio.path), "-map", "0:v:0", "-map", "1:a:0",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{sum(c.frames for c in cuts) / FPS:.3f}",
             "-movflags", "+faststart", str(temp)],
            settings.ffmpeg_timeout_seconds,
        )
        check_video(temp, audio.duration, settings)
    with files.replacing(poster) as temp:
        _poster(part, stills, temp)


def check_video(path: Path, expected: float, settings: Settings) -> float:
    info = ffmpeg.probe(path, settings.ffmpeg_timeout_seconds)
    video, audio = ffmpeg.stream(info, "video"), ffmpeg.stream(info, "audio")
    duration = float(info["format"].get("duration", 0))
    if not video or not audio:
        raise MediaError("The finished video is missing its picture or its sound")
    found = (video["width"], video["height"], video["codec_name"], video["pix_fmt"], audio["codec_name"], video["avg_frame_rate"])
    if found != (W, H, "h264", "yuv420p", "aac", f"{FPS}/1"):
        raise MediaError(f"The finished video has the wrong format: {found}")
    lengths = [duration, float(video.get("duration", 0)), float(audio.get("duration", 0))]
    if any(abs(length - expected) > 0.25 for length in lengths):
        raise MediaError(f"The finished video should last {expected:.1f}s, but picture and sound last {lengths[1]:.1f}s and {lengths[2]:.1f}s")
    return duration
