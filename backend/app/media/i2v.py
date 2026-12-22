"""Animator worker: free image-to-video on a Hugging Face ZeroGPU Space. Best effort, never fatal."""
import inspect
import os
import random
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from ..config import Settings
from ..schemas import PartSpec
from . import ffmpeg, files

Emit = Callable[[str, str, str], None]

WIDTH, HEIGHT, FPS = 512, 896, 30  # LTX wants multiples of 32
MAX_FRAMES = 161
CONNECT_SECONDS = 45
MIN_CLIP_SECONDS = 0.8
MAX_FAILURES_IN_A_ROW = 2
QUOTA_PAUSE_SECONDS = 3 * 3600
DOWNLOAD_PREFIX = "shorts-i2v-"
NEGATIVE = "worst quality, blurry, jittery, distorted face, extra limbs, morphing, text, watermark"
_QUOTA = re.compile(r"quota|too many requests|\b429\b|rate.?limit", re.I)

_quota_blocked_until = 0.0  # process wide, so the second part does not ask again


class _Unavailable(Exception):
    pass


def within(seconds: float, work: Callable[[], Any]) -> Any:
    """Run `work` and give up on time. A daemon thread is used because a pool would wait for a hung call on exit."""
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["value"] = work()
        except BaseException as error:  # noqa: BLE001 - handed to the caller below
            box["error"] = error

    thread = threading.Thread(target=target, daemon=True, name="i2v")
    thread.start()
    thread.join(max(0.0, seconds))
    if thread.is_alive():
        raise TimeoutError(f"no answer within {seconds:.0f} seconds")
    if "error" in box:
        raise box["error"]
    return box["value"]


def connect(settings: Settings) -> Any:
    os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
    from gradio_client import Client

    options: dict[str, Any] = {
        "verbose": False,
        "download_files": tempfile.mkdtemp(prefix=DOWNLOAD_PREFIX),
        # gradio_client has no read timeout of its own; without one a dead stream keeps its threads for ever.
        "httpx_kwargs": {"timeout": httpx.Timeout(settings.i2v_clip_timeout_seconds + 30, connect=20)},
    }
    accepted = inspect.signature(Client.__init__).parameters
    options = {k: v for k, v in options.items() if k in accepted}
    if settings.hf_token:
        options["token" if "token" in accepted else "hf_token"] = settings.hf_token
    return Client(settings.i2v_space, **options)


# --- finding the endpoint ---
def _describe(parameter: dict[str, Any]) -> str:
    return f"{parameter.get('parameter_name') or ''} {parameter.get('label') or ''}".lower().replace("_", " ")


def find_endpoint(api: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return submit() arguments that select the endpoint, and its parameters."""
    best: tuple[int, dict[str, Any], list[dict[str, Any]]] | None = None
    named = [({"api_name": name}, name, e) for name, e in (api.get("named_endpoints") or {}).items()]
    unnamed = [({"fn_index": int(i)}, "", e) for i, e in (api.get("unnamed_endpoints") or {}).items()]
    for select, name, endpoint in named + unnamed:
        parameters = endpoint.get("parameters") or []
        texts = [_describe(p) for p in parameters]
        if not any("prompt" in t for t in texts) or not any("image" in t for t in texts):
            continue
        label = name.lower().replace("-", "_")
        score = 4 * ("image_to_video" in label or "i2v" in label) + 2 * ("generate" in label) + len(parameters) / 100
        score -= 3 * ("text_to_video" in label or "video_to_video" in label)
        if best is None or score > best[0]:
            best = (score, select, parameters)
    if best is None:
        raise _Unavailable("the Space has no image-to-video endpoint")
    return best[1], best[2]


def build_arguments(parameters: list[dict[str, Any]], image: Any, prompt: str, seconds: float) -> list[Any]:
    """Match inputs by name, because the Space has changed its inputs before."""
    frames = min(MAX_FRAMES, max(25, 8 * round(seconds * FPS / 8) + 1))
    rules: list[tuple[str, Any]] = [  # first match wins, so the narrow names come first
        ("frames to use", 0), ("negative", NEGATIVE), ("prompt", prompt), ("randomize", False), ("seed", random.randrange(2**31)),
        ("mode", "image-to-video"), ("height", HEIGHT), ("width", WIDTH), ("guidance", 1.0), ("texture", False),
        ("num frames", frames), ("number of frames", frames), ("duration", round(min(frames / FPS, 8.5), 1)),
        ("steps", 8), ("image", image), ("video", None),
    ]
    values = []
    for parameter in parameters:
        text = _describe(parameter)
        for word, value in rules:
            if word in text:
                values.append(value)
                break
        else:
            if not parameter.get("parameter_has_default"):
                raise _Unavailable(f"the Space asks for an unknown input: {text.strip() or 'unnamed'}")
            values.append(parameter.get("parameter_default"))
    return values


def _find_video(result: Any) -> Path | None:
    if isinstance(result, (str, Path)):
        path = Path(result)
        return path if path.suffix.lower() in {".mp4", ".webm", ".mov", ".mkv"} and path.exists() else None
    children = result.values() if isinstance(result, dict) else result if isinstance(result, (list, tuple)) else ()
    return next((found for child in children if (found := _find_video(child))), None)


# --- clips ---
def _animate(client: Any, endpoint: tuple[dict[str, Any], list[dict[str, Any]]], image: Path, prompt: str, seconds: float,
             timeout: float) -> Path:
    from gradio_client import handle_file

    select, parameters = endpoint
    jobs: list[Any] = []

    def call() -> Any:
        jobs.append(client.submit(*build_arguments(parameters, handle_file(str(image)), prompt, seconds), **select))
        return jobs[0].result(timeout=timeout)

    try:
        result = within(timeout, call)
    except TimeoutError:
        if jobs:
            threading.Thread(target=jobs[0].cancel, daemon=True).start()  # cancel() talks to the Space and can hang too
        raise
    video = _find_video(result)
    if video is None:
        raise _Unavailable("the Space returned no video file")
    return video


def _keep(video: Path, target: Path, key: str, settings: Settings) -> None:
    info = ffmpeg.probe(video, settings.ffmpeg_timeout_seconds)
    if not ffmpeg.stream(info, "video") or float(info["format"].get("duration", 0)) < MIN_CLIP_SECONDS:
        raise _Unavailable("the Space returned an empty clip")
    with files.replacing(target, key) as temp:
        shutil.copyfile(video, temp)


def _clip_order(part: PartSpec) -> list[int]:
    """The free quota rarely covers every shot, so the opening and the shocks go first."""
    strong = [i for i, line in enumerate(part.dialogue) if line.emotion in ("shocked", "twist")]
    return list(dict.fromkeys([0, *strong, *range(len(part.shots))]))


def _reason(error: BaseException) -> str:
    if isinstance(error, TimeoutError):
        return "the Space did not answer in time"
    return (str(error).strip().splitlines() or [type(error).__name__])[0][:140] or type(error).__name__


def animate_shots(
    part: PartSpec, stills: list[Path], seconds: list[float], work: Path, settings: Settings, emit: Emit,
    connector: Callable[[Settings], Any] = connect,
) -> list[Path | None]:
    global _quota_blocked_until
    total = len(stills)
    clips: list[Path | None] = [None] * total
    if settings.demo or not settings.enable_free_i2v:
        emit("animator", "done", "Using camera motion on every shot")
        return clips

    keys = [files.key_of("clip", files.stored_key(stills[i]), part.shots[i].motion_prompt) for i in range(total)]
    for index in range(total):
        path = work / f"clip_{index}.mp4"
        if files.is_current(path, keys[index]):
            clips[index] = path
    todo = [i for i in _clip_order(part) if clips[i] is None]
    deadline = time.monotonic() + settings.i2v_total_budget_seconds
    problem = "the free GPU quota is used up for now" if time.monotonic() < _quota_blocked_until else ""

    client = endpoint = None
    if todo and not problem:
        emit("animator", "working", "Connecting to the free video Space")
        try:
            client = within(min(CONNECT_SECONDS, settings.i2v_total_budget_seconds), lambda: connector(settings))
            endpoint = find_endpoint(client.view_api(print_info=False, return_format="dict"))
        except Exception as error:  # noqa: BLE001 - any trouble here only costs the animation
            problem = _reason(error)

    failures = 0
    for index in todo:
        left = deadline - time.monotonic()
        if problem or client is None or endpoint is None:
            break
        if left < 15 and left < settings.i2v_clip_timeout_seconds:
            problem = "the time budget is used up"
            break
        emit("animator", "working", f"Animating shot {index + 1} of {total}")
        try:
            path = work / f"clip_{index}.mp4"
            timeout = min(settings.i2v_clip_timeout_seconds, left)
            prompt = part.shots[index].motion_prompt or part.shots[index].image_prompt
            _keep(_animate(client, endpoint, stills[index], prompt, seconds[index], timeout), path, keys[index], settings)
            clips[index] = path
            failures = 0
        except Exception as error:  # noqa: BLE001
            failures += 1
            if _QUOTA.search(str(error)):
                _quota_blocked_until = time.monotonic() + QUOTA_PAUSE_SECONDS
                problem = "the free GPU quota is used up for now"
            elif failures >= MAX_FAILURES_IN_A_ROW:
                problem = _reason(error)

    downloads = Path(getattr(client, "output_dir", None) or "-")
    if downloads.name.startswith(DOWNLOAD_PREFIX):
        shutil.rmtree(downloads, ignore_errors=True)
    made = sum(clip is not None for clip in clips)
    if problem:
        emit("animator", "warn", f"Free animation stopped: {problem}")
    emit("animator", "done", f"Animated {made} of {total} shots" + ("" if made == total else ", camera motion on the rest"))
    return clips
