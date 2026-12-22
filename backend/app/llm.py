"""One call for every agent: editable system prompt in, validated object out."""
import asyncio
from collections.abc import Callable
from typing import TypeVar

import openai
from pydantic import BaseModel

from .config import Settings
from .errors import SetupError

T = TypeVar("T", bound=BaseModel)


class BadOutput(ValueError):
    """The answer has the right shape but breaks a production rule. The message is sent back to the model."""


class LLM:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client: openai.AsyncOpenAI | None = None

    async def ask(self, system: str, task: str, shape: type[T], check: Callable[[T], None] | None = None, fast: bool = False) -> T:
        if self.settings.demo:
            from .demo import fake_answer

            await asyncio.sleep(1.5)
            answer = fake_answer(shape, task)
            if check:
                check(answer)
            return answer

        self._client = self._client or openai.AsyncOpenAI(
            api_key=self.settings.openai_api_key, base_url=self.settings.openai_base_url, timeout=300, max_retries=3)
        messages = [{"role": "user", "content": task}]
        problem = ""
        for _ in range(3):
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
            answer = response.output_parsed
            if answer is None:
                problem = "the model refused or stopped early"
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
