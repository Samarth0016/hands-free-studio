"""Optional acted Hindi voices from the Gemini API. Each line is one request, so a story needs more than the free tier gives in a day."""
import base64
import re
import time
from collections.abc import Callable

import httpx

from ..config import Settings
from .ffmpeg import MediaError

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
TRIES = 5
MAX_WAIT = 65  # Google also limits requests per minute


def _wait(response: httpx.Response, attempt: int) -> float:
    asked = re.search(r'"retryDelay":\s*"([\d.]+)s"', response.text)
    return min(MAX_WAIT, float(asked[1]) + 1 if asked else 5 * 2**attempt)


def speak(
    text: str, voice: str, style: str, settings: Settings, client: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep,
) -> bytes:
    """Return a WAV file. Raises MediaError when Gemini can't do it."""
    body = {
        "model": settings.gemini_voice_model,
        "input": [{"type": "user_input", "content": [{
            "type": "text", "text": text,
            "annotations": [{"type": "speech_metadata", "style": f"{style}; natural Indian Hindi, like dialogue in a film"}],
        }]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    problem = ""
    with client or httpx.Client(timeout=120) as http:
        for attempt in range(TRIES):
            try:
                response = http.post(URL, json=body, headers={"x-goog-api-key": settings.gemini_api_key})
            except httpx.HTTPError as error:
                problem = str(error) or type(error).__name__
                sleep(5)
                continue
            if response.status_code == 200:
                sound = _audio(response.json())
                if sound:
                    return sound
                problem = "no audio in the answer"
                continue
            problem = f"error {response.status_code} {' '.join(response.text.split())[:160]}"
            if "PerDay" in response.text or (response.status_code != 429 and response.status_code < 500):
                break
            if attempt < TRIES - 1:
                sleep(_wait(response, attempt))
    raise MediaError(problem)


def _audio(answer: dict) -> bytes | None:
    for step in answer.get("steps", []):
        for content in step.get("content", []) if step.get("type") == "model_output" else []:
            if content.get("type") == "audio" and content.get("data"):
                sound = base64.b64decode(content["data"])
                return sound if sound[:4] == b"RIFF" else None
    return None
