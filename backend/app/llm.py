"""One call for every agent: editable system prompt in, validated object out."""
import asyncio
from collections.abc import Callable
from typing import TypeVar

import openai
from pydantic import BaseModel, ValidationError

from .config import Settings
from .errors import SetupError
from .gemini_text import Gemini

T = TypeVar("T", bound=BaseModel)


class BadOutput(ValueError):
    """The answer has the right shape but breaks a production rule. The message is sent back to the model."""


class LLM:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client: openai.AsyncOpenAI | None = None
        self._gemini: Gemini | None = None

    async def ask(self, system: str, task: str, shape: type[T], check: Callable[[T], None] | None = None, fast: bool = False) -> T:
        if self.settings.demo:
            from .demo import fake_answer

            await asyncio.sleep(1.5)
            answer = fake_answer(shape, task)
            if check:
                check(answer)
            return answer

        messages = [{"role": "user", "content": task}]
        problem = ""
        for _ in range(3):
            answer = await (self._ask_openai if self.settings.openai_api_key else self._ask_gemini)(system, messages, shape, fast)
            if answer is None:
                problem = "the model refused, stopped early or left something out"
                continue
            try:
                if check:
                    check(answer)
                return answer
            except BadOutput as e:
                problem = str(e)
                messages = [
                    {"role": "user", "content": task},
                    {"role": "assistant", "content": answer.model_dump_json()},
                    {"role": "user", "content": f"This can't be produced yet: {problem}. Return the full corrected version."},
                ]
        raise RuntimeError(f"No usable answer after 3 tries: {problem}")

    async def _ask_openai(self, system: str, messages: list[dict], shape: type[T], fast: bool) -> T | None:
        self._client = self._client or openai.AsyncOpenAI(
            api_key=self.settings.openai_api_key, base_url=self.settings.openai_base_url, timeout=300, max_retries=3)
        try:
            response = await self._client.responses.parse(
                model=self.settings.openai_fast_model if fast else self.settings.openai_model,
                instructions=system, input=messages, text_format=shape, store=False)
        except (openai.AuthenticationError, openai.PermissionDeniedError) as e:
            raise SetupError("OpenAI rejected the key. Check OPENAI_API_KEY in .env") from e
        except openai.NotFoundError as e:
            raise SetupError("OpenAI does not offer the chosen model to this key. Check OPENAI_MODEL and OPENAI_FAST_MODEL in .env") from e
        except openai.RateLimitError as e:
            if getattr(e, "code", "") == "insufficient_quota":
                raise SetupError("The OpenAI account is out of credit") from e
            raise
        return response.output_parsed

    async def _ask_gemini(self, system: str, messages: list[dict], shape: type[T], fast: bool) -> T | None:
        self._gemini = self._gemini or Gemini(self.settings)
        try:
            return shape.model_validate_json(await self._gemini.ask(system, messages, shape, fast) or "")
        except ValidationError:
            return None
