"""Google Gemini for the script agents. Its free tier allows only a few requests a minute and a day, for each model."""
import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import openai
from pydantic import BaseModel

from .config import Settings
from .errors import QuotaError, SetupError

log = logging.getLogger(__name__)

URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
TRIES = 6
BUSY_TRIES = 3  # "high demand" is common on the free tier, and another model is often free
ROUNDS = 2
MAX_WAIT = 65  # the free tier counts requests per minute


def new_day() -> datetime:
    """Daily limits reset at midnight Pacific time; five minutes leave a margin."""
    tomorrow = datetime.now(ZoneInfo("America/Los_Angeles")) + timedelta(days=1)
    return tomorrow.replace(hour=0, minute=5, second=0, microsecond=0)


def flat_schema(shape: type[BaseModel]) -> dict:
    """The schema with nested shapes written out in place, because Gemini's docs promise no support for $ref."""
    schema = shape.model_json_schema()
    shapes = schema.pop("$defs", {})

    def walk(node):
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            rest = {k: v for k, v in node.items() if k != "$ref"}
            return walk({**shapes[node["$ref"].rsplit("/", 1)[1]], **rest})
        return {k: walk(v) for k, v in node.items()}

    return walk(schema)


def _wait(error: openai.APIError, attempt: int) -> float:
    asked = re.search(r'"retryDelay":\s*"([\d.]+)s"', error.response.text) if isinstance(error, openai.APIStatusError) else None
    return min(MAX_WAIT, float(asked[1]) + 1 if asked else 5 * 2**attempt)


class Gemini:
    def __init__(self, settings: Settings, client: openai.AsyncOpenAI | None = None, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self.settings, self.sleep = settings, sleep
        self.client = client or openai.AsyncOpenAI(api_key=settings.gemini_api_key, base_url=URL, timeout=300, max_retries=0)
        self.used_up: dict[str, datetime] = {}

    async def ask(self, system: str, messages: list[dict], shape: type[BaseModel], fast: bool) -> str | None:
        """The answer as JSON text. Every model has its own allowance, so the next one takes over when one is used up or down."""
        models = [m.strip() for m in (self.settings.gemini_fast_models if fast else self.settings.gemini_models).split(",") if m.strip()]
        problem: openai.APIError | None = None
        for model in models * ROUNDS:
            if self.used_up.get(model, datetime.now().astimezone()) > datetime.now().astimezone():
                continue
            try:
                return await self._ask(model, system, messages, shape)
            except openai.NotFoundError as e:
                problem = e
            except openai.RateLimitError as e:
                if "PerDay" in e.response.text:
                    self.used_up[model] = new_day()
                else:
                    problem = e
            except (openai.InternalServerError, openai.APIConnectionError) as e:
                problem = e
            log.warning("Gemini model %s can't answer now: %s", model, problem or "daily limit")
        if isinstance(problem, openai.NotFoundError):
            raise SetupError("Gemini does not offer the chosen models to this key. Check GEMINI_MODELS and GEMINI_FAST_MODELS in .env") from problem
        if problem:
            raise RuntimeError(f"Gemini is not answering: {str(problem)[:200]}") from problem
        wait = new_day() - datetime.now().astimezone()
        raise QuotaError("Today's free Gemini requests are used up", int(wait.total_seconds() // 60) + 1)

    async def _ask(self, model: str, system: str, messages: list[dict], shape: type[BaseModel]) -> str | None:
        for attempt in range(TRIES):
            try:
                response = await self.client.chat.completions.create(
                    model=model, messages=[{"role": "system", "content": system}, *messages],
                    response_format={"type": "json_schema", "json_schema": {"name": shape.__name__, "strict": True, "schema": flat_schema(shape)}})
                return response.choices[0].message.content if response.choices else None
            except (openai.AuthenticationError, openai.PermissionDeniedError) as e:
                raise SetupError("Gemini rejected the key. Check GEMINI_API_KEY in .env") from e
            except openai.BadRequestError as e:
                if "api key" in e.response.text.lower():
                    raise SetupError("Gemini rejected the key. Check GEMINI_API_KEY in .env") from e
                raise RuntimeError(f"Gemini refused the request: {' '.join(e.response.text.split())[:300]}") from e
            except (openai.RateLimitError, openai.InternalServerError, openai.APIConnectionError) as e:
                limited = isinstance(e, openai.RateLimitError)
                if (limited and "PerDay" in e.response.text) or attempt + 1 >= (TRIES if limited else BUSY_TRIES):
                    raise
                await self.sleep(_wait(e, attempt))
