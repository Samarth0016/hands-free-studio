"""The AI agents, built with LangChain. Each call builds one agent from its editable prompt and the shape its answer must have.

Middleware does the rest: production rules send a broken answer back to the agent, a hiccup is tried again, and when a model has used up
its daily allowance or is overloaded, the next one takes over.
"""
import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, time, timedelta
from typing import TypeVar
from zoneinfo import ZoneInfo

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ModelFallbackMiddleware, ModelRetryMiddleware, hook_config
from langchain.agents.structured_output import ProviderStrategy, StructuredOutputError
from langchain_core.exceptions import (
    ModelAuthenticationError, ModelError, ModelInvalidRequestError, ModelNotFoundError, ModelPermissionDeniedError, ModelRateLimitError,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from .config import Settings
from .errors import NO_CONNECTION, QuotaError, SetupError
from .model_usage import Record

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
TRIES = 3
TIMEOUT = 420  # seconds; a free Gemini model can take minutes for the scenes of a reel
BUSY_MINUTES = 10  # a wait, not a failure: free Gemini is often overloaded for a while


class BadOutput(ValueError):
    """The answer has the right shape but breaks a production rule. The message is sent back to the agent."""


class ProductionRules(AgentMiddleware):
    """Checks every answer in code, so an edited prompt can't break the pipeline."""

    def __init__(self, check: Callable[[BaseModel], None]):
        super().__init__()
        self.check, self.tries = check, 0

    @hook_config(can_jump_to=["model"])
    def after_model(self, state, runtime):
        self.tries += 1
        try:
            self.check(state["structured_response"])
        except BadOutput as e:
            if self.tries == TRIES:
                raise RuntimeError(f"No usable answer after {TRIES} tries: {e}") from e
            return {"messages": [HumanMessage(f"This can't be produced yet: {e}. Return the full corrected version.")], "jump_to": "model"}


class RecordModelUsage(AgentMiddleware):
    def __init__(self, record: Record):
        self.record = record

    async def awrap_model_call(self, request, handler):
        # Inside the fallback and retry middleware, request.model is the actual provider invoked.
        model = getattr(request.model, "model", None) or getattr(request.model, "model_name", None)
        try:
            response = await handler(request)
        except ModelRateLimitError:
            if model:
                self.record(model, True)
            raise
        if model:
            self.record(model, False)
        return response


def _used_up(error: Exception) -> bool:
    return isinstance(error, ModelRateLimitError) and "PerDay" in str(error)


def _renewal() -> datetime:
    """Google counts the free requests by the day in California."""
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    return datetime.combine(now.date() + timedelta(days=1), time(), now.tzinfo)


def _no_credit(error: Exception) -> bool:
    return getattr(error, "code", None) == "insufficient_quota"


def _cut_off(error: Exception) -> bool:
    """The connection was there and broke before the answer came. LangChain passes this on just as the HTTP library raised it, which can be httpx or httpx2."""
    kinds = {kind.__name__ for kind in type(error).__mro__}
    return "TransportError" in kinds and not kinds & NO_CONNECTION


def _try_again(error: Exception) -> bool:
    passing = isinstance(error, StructuredOutputError) or _cut_off(error) or (isinstance(error, ModelError) and error.is_retryable)
    return passing and not _used_up(error) and not _no_credit(error)


def _try_next_model(error: Exception) -> bool:
    return not isinstance(error, (ModelAuthenticationError, ModelPermissionDeniedError, ModelInvalidRequestError))


class Agents:
    def __init__(self, settings: Settings, record_usage: Record | None = None):
        self.settings = settings
        self.record_usage = record_usage

    def models(self, fast: bool) -> list[BaseChatModel]:
        """The model to use, then the ones that can take over."""
        s = self.settings
        if s.openai_api_key:
            return [ChatOpenAI(model=s.openai_fast_model if fast else s.openai_model, api_key=s.openai_api_key,
                               use_responses_api=True, store=False, timeout=TIMEOUT, max_retries=0)]
        names = (s.gemini_fast_models if fast else s.gemini_models).split(",")
        # For this client max_retries=1 means one request. The middleware below does the retrying.
        return [ChatGoogleGenerativeAI(model=n.strip(), api_key=s.gemini_api_key, timeout=TIMEOUT, max_retries=1) for n in names if n.strip()]

    async def ask(self, system: str, task: str | list[dict], shape: type[T], check: Callable[[T], None] | None = None, fast: bool = False) -> T:
        """task is a text, or a list of texts and pictures."""
        if self.settings.demo:
            from .demo import fake_answer

            await asyncio.sleep(1.5)
            answer = fake_answer(shape, task)
            if check:
                check(answer)
            return answer

        first, *others = self.models(fast)
        middleware = [ProductionRules(check)] if check else []
        if others:
            middleware.append(ModelFallbackMiddleware(*others, fallback_on=_try_next_model))
        middleware.append(ModelRetryMiddleware(max_retries=TRIES - 1, retry_on=_try_again, on_failure="error", initial_delay=8, max_delay=60))
        if self.record_usage:
            middleware.append(RecordModelUsage(self.record_usage))
        agent = create_agent(first, system_prompt=system, response_format=ProviderStrategy(shape, strict=True), middleware=middleware)
        try:
            result = await agent.ainvoke({"messages": [HumanMessage(task)]})
        except Exception as e:
            if not (isinstance(e, (ModelError, StructuredOutputError)) or _cut_off(e)):
                raise
            log.warning("No answer for %s: %s", shape.__name__, " ".join(str(e).split())[:1500])
            raise self.explain(e) from e
        return result["structured_response"]

    def explain(self, error: Exception) -> Exception:
        name, key = ("OpenAI", "OPENAI") if self.settings.openai_api_key else ("Gemini", "GEMINI")
        if isinstance(error, (ModelAuthenticationError, ModelPermissionDeniedError)) or (
                isinstance(error, ModelInvalidRequestError) and "api key" in str(error).lower()):
            return SetupError(f"{name} rejected the key. Check {key}_API_KEY in .env")
        if isinstance(error, ModelNotFoundError):
            return SetupError(f"{name} does not offer the chosen model to this key. Check the {key} models in .env")
        if _no_credit(error):
            return SetupError("The OpenAI account is out of credit")
        if _used_up(error):
            return QuotaError(f"Today's free Gemini requests are used up. Google gives new ones at {_renewal().astimezone(self.settings.tz):%-I:%M %p}")
        if _cut_off(error) or (isinstance(error, ModelError) and error.is_retryable):
            return QuotaError(f"{name} is overloaded right now", BUSY_MINUTES)
        return RuntimeError(f"{name} is not answering: {' '.join(str(error).split())[:200]}")
