"""Artist worker: FLUX.2 pictures from Cloudflare Workers AI."""
import base64
import binascii
import io
import random
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from ..config import Settings
from ..errors import QuotaError, SetupError
from ..schemas import Character, PartSpec
from . import demo, files
from .ffmpeg import MediaError

Emit = Callable[[str, str, str], None]

API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
ANCHOR_FALLBACK = "@cf/black-forest-labs/flux-2-klein-4b"
SHOT_SIZE = (768, 1344)
ANCHOR_SIZE = (768, 1024)
REFERENCE_SIDE = 504  # the API wants every reference smaller than 512x512
MAX_REFERENCES = 4
MAX_PROMPT = 2000
PARALLEL = 3
BACKOFF = (2, 6, 15)
RATE_LIMIT_WAIT_MINUTES = 15

LOOK = "Stylised 3D animated film look, cinematic lighting, rich detail."
FRAMING = (
    "Vertical 9:16 frame, one single picture, faces in the upper two thirds, calm uncluttered lower third. "
    "No text, letters, captions, logos or watermark."
)
_ALLOWANCE = re.compile(r"neuron|daily[\w\s]*allocation|free allocation", re.I)
_FLAGGED = re.compile(r"flagged|nsfw|safety|moderat", re.I)


def minutes_to_reset(now: datetime | None = None) -> int:
    """The free allowance resets at 00:00 UTC; 00:05 leaves a margin."""
    now = now or datetime.now(UTC)
    reset = now.replace(hour=0, minute=5, second=0, microsecond=0)
    if reset <= now:
        reset += timedelta(days=1)
    return max(1, -int((now - reset).total_seconds() // 60))


class CloudflareImages:
    def __init__(self, settings: Settings, client: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep):
        if not settings.cloudflare_account_id or not settings.cloudflare_api_token:
            raise SetupError("Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env to draw pictures")
        self._account = settings.cloudflare_account_id.strip()
        self._headers = {"Authorization": f"Bearer {settings.cloudflare_api_token.strip()}"}
        self._client = client or httpx.Client(timeout=httpx.Timeout(settings.image_timeout_seconds, connect=20))
        self._sleep = sleep

    def close(self) -> None:
        self._client.close()

    def generate(self, model: str, prompt: str, size: tuple[int, int], seed: int, references: list[bytes] = ()) -> Image.Image:
        problem = ""
        rate_limited = False
        for attempt in range(len(BACKOFF) + 1):
            if attempt:
                self._sleep(BACKOFF[attempt - 1] * random.uniform(0.8, 1.2))
            # Text fields go in as parts too: httpx only sends multipart when `files` is not empty.
            form: list[tuple[str, Any]] = [
                ("prompt", (None, prompt)), ("width", (None, str(size[0]))), ("height", (None, str(size[1]))),
                ("seed", (None, str(seed))),
            ]
            form += [(f"input_image_{i}", (f"ref{i}.jpg", data, "image/jpeg")) for i, data in enumerate(references)]
            try:
                response = self._client.post(API.format(account=self._account, model=model), headers=self._headers, files=form)
            except httpx.TransportError as error:
                problem, rate_limited = f"no answer from Cloudflare ({type(error).__name__})", False
                continue
            if response.is_success:
                try:
                    return _decode(response)
                except (ValueError, KeyError, TypeError, OSError) as error:
                    problem, rate_limited = f"unreadable picture ({error})", False
                    continue
            problem = _check(response)
            rate_limited = response.status_code == 429
            if rate_limited or response.status_code >= 500 or response.status_code == 408:
                continue
            if _FLAGGED.search(problem):
                seed += 1  # the filter judges the finished picture, so another seed can pass
                continue
            break
        if rate_limited:
            raise QuotaError(f"Cloudflare keeps limiting image requests: {problem}", RATE_LIMIT_WAIT_MINUTES)
        raise MediaError(f"Cloudflare could not draw the picture with {model}: {problem}")


def _check(response: httpx.Response) -> str:
    """Return the error text, or raise when waiting or a new key is the only cure."""
    try:
        errors = response.json().get("errors") or []
        codes = {int(e.get("code", 0)) for e in errors}
        text = "; ".join(str(e.get("message", "")) for e in errors)
    except (ValueError, AttributeError, TypeError):
        codes, text = set(), ""
    text = (text or response.text or "no details")[:300]
    if 4006 in codes or _ALLOWANCE.search(text):
        raise QuotaError("Today's free Cloudflare image allowance is used up", minutes_to_reset())
    if response.status_code in (401, 403) or 10000 in codes:
        raise SetupError(f"Cloudflare refused the API token. It needs the Workers AI permission, and an IP filter on it must allow this computer ({text})")
    if codes & {7000, 7003}:
        raise SetupError(f"Cloudflare does not know this account. Check CLOUDFLARE_ACCOUNT_ID ({text})")
    return f"HTTP {response.status_code}, {text}"


def _decode(response: httpx.Response) -> Image.Image:
    try:
        data = base64.b64decode(response.json()["result"]["image"])
    except binascii.Error as error:
        raise ValueError(str(error)) from error
    image = Image.open(io.BytesIO(data))
    image.load()
    return image.convert("RGB")


def _reference(path: Path) -> bytes:
    image = Image.open(path).convert("RGB")
    image.thumbnail((REFERENCE_SIDE, REFERENCE_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92)
    return out.getvalue()


def _seed(*inputs: Any) -> int:
    return int(files.key_of(*inputs)[:7], 16)


def cast_of(part: PartSpec, index: int) -> list[Character]:
    by_key = {c.key.lower(): c for c in part.characters}
    return [by_key[k] for k in dict.fromkeys(r.strip().lower() for r in part.shots[index].ref_chars) if k in by_key][:MAX_REFERENCES]


def shot_prompt(part: PartSpec, index: int) -> str:
    who = " ".join(
        f"Reference image {n} is {c.key.title()}: {c.appearance.strip().rstrip('.')}. Keep this exact face, hair and outfit."
        for n, c in enumerate(cast_of(part, index), 1)
    )
    scene = part.shots[index].image_prompt.strip()
    rest = " ".join(filter(None, [who, LOOK, FRAMING]))
    return f"{scene[: max(200, MAX_PROMPT - len(rest) - 1)]} {rest}"


_anchor_lock = threading.Lock()


def _draw_anchor(api: CloudflareImages, character: Character, series_id: str, path: Path, settings: Settings) -> None:
    prompt = (
        f"Character portrait of {character.key.title()}: {character.appearance}. One person, waist up, facing the camera, "
        f"neutral expression, plain soft grey background, even light. {LOOK} No text or watermark."
    )
    models = list(dict.fromkeys([settings.cf_anchor_model, ANCHOR_FALLBACK]))
    for model in models:
        try:
            image = api.generate(model, prompt[:MAX_PROMPT], ANCHOR_SIZE, _seed(series_id, character.key))
            break
        except MediaError:
            if model == models[-1]:
                raise
    with files.replacing(path, files.key_of("anchor", character.appearance)) as temp:
        image.save(temp, "JPEG", quality=95)


def draw_shots(
    part: PartSpec, series_dir: Path, work: Path, settings: Settings, emit: Emit, api: CloudflareImages | None = None
) -> list[Path]:
    total = len(part.shots)
    paths = [work / f"shot_{i}.jpg" for i in range(total)]
    if settings.demo:
        for index, path in enumerate(paths):
            emit("artist", "working", f"Drawing shot {index + 1} of {total}")
            key = files.key_of("demo", part.shots[index].model_dump(), part.dialogue[index].speaker)
            if not files.is_current(path, key):
                with files.replacing(path, key) as temp:
                    demo.draw_scene(part, index, temp)
        emit("artist", "done", f"Drew {total} demo pictures")
        return paths

    casts = [cast_of(part, i) for i in range(total)]
    keys = [
        files.key_of("shot", part.shots[i].image_prompt, [(c.key, c.appearance) for c in casts[i]]) for i in range(total)
    ]
    todo = [i for i in range(total) if not files.is_current(paths[i], keys[i])]
    if not todo:
        emit("artist", "done", f"All {total} pictures were already drawn")
        return paths

    client = api or CloudflareImages(settings)
    try:
        anchors = _anchors(part, {c.key for i in todo for c in casts[i]}, series_dir, settings, emit, client)

        def draw(index: int) -> None:
            image = client.generate(
                settings.cf_shot_model, shot_prompt(part, index), SHOT_SIZE,
                _seed(part.series_id, part.part_number, index), [anchors[c.key] for c in casts[index]],
            )
            with files.replacing(paths[index], keys[index]) as temp:
                image.save(temp, "JPEG", quality=95)

        finished = total - len(todo)
        emit("artist", "working", f"Drawing shot {finished + 1} of {total}")
        with ThreadPoolExecutor(PARALLEL) as pool:
            jobs = [pool.submit(draw, i) for i in todo]
            try:
                for job in as_completed(jobs):
                    job.result()
                    finished += 1
                    if finished < total:
                        emit("artist", "working", f"Drawing shot {finished + 1} of {total}")
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                raise
    finally:
        if api is None:
            client.close()
    emit("artist", "done", f"Drew {total} pictures")
    return paths


def _anchors(
    part: PartSpec, wanted: set[str], series_dir: Path, settings: Settings, emit: Emit, client: CloudflareImages
) -> dict[str, bytes]:
    """One portrait per character for the whole series. The lock keeps two parts from drawing different ones."""
    references: dict[str, bytes] = {}
    with _anchor_lock:
        for character in part.characters:
            if character.key not in wanted:
                continue
            name = re.sub(r"[^\w-]", "_", character.key.lower())
            path = series_dir / "anchors" / f"{name}.jpg"
            if not files.is_current(path, files.key_of("anchor", character.appearance)):
                emit("artist", "working", f"Designing {character.key.title()}")
                _draw_anchor(client, character, part.series_id, path, settings)
            references[character.key] = _reference(path)
    return references
