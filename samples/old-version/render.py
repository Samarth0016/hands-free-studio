"""Turns one part of a story into a finished Short: voice, artist, animator, editor."""
from collections.abc import Callable
from pathlib import Path

from ..config import Settings
from ..schemas import PartSpec, RenderResult
from . import edit, ffmpeg, i2v, images, voices

Emit = Callable[[str, str, str], None]


def render_part(part: PartSpec, series_dir: Path, settings: Settings, emit: Emit) -> RenderResult:
    """Render the part, or finish a half-done render: every intermediate that still matches is reused."""
    if not part.dialogue or len(part.shots) != len(part.dialogue):
        raise ffmpeg.MediaError(f"Part {part.part_number} has {len(part.dialogue)} lines but {len(part.shots)} shots")
    series_dir = Path(series_dir).resolve()
    work = series_dir / f"p{part.part_number}"
    work.mkdir(parents=True, exist_ok=True)
    for leftover in work.glob(".*"):  # temp files of a run that was killed
        leftover.unlink(missing_ok=True)
    video = series_dir / part.filename
    poster = video.with_suffix(".jpg")

    audio = voices.build_audio(part, work, settings, emit)
    stills = images.draw_shots(part, series_dir, work, settings, emit)
    seconds = [cut.frames / edit.FPS for cut in edit.plan_cuts(audio)]
    clips = i2v.animate_shots(part, stills, seconds, work, settings, emit)
    edit.edit_part(part, stills, clips, audio, work, video, poster, settings, emit)
    duration = edit.check_video(video, audio.duration, settings)
    emit("editor", "done", f"Finished a {duration:.0f} second video")
    return RenderResult(
        video_path=str(video), poster_path=str(poster), duration=round(duration, 2),
        visual_source="demo" if settings.demo else "flux-2", animated_shots=sum(clip is not None for clip in clips),
    )
