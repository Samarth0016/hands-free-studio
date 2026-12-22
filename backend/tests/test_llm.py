"""The real client against canned HTTP answers."""
import asyncio
import json

import httpx
import openai
import pytest
from app import gemini_text
from app.config import Settings
from app.errors import QuotaError, SetupError
from app.llm import LLM, BadOutput
from app.schemas import Lessons, Listing, Review, Scouting, ShotList, Story

GOOD = {"what_works": ["a"], "what_to_avoid": [], "next_experiment": "b"}


def llm_with(*answers):
    seen = []

    def handle(request):
        seen.append(json.loads(request.content))
        status, body = answers[min(len(seen), len(answers)) - 1]
        if status != 200:
            return httpx.Response(status, json=body)
        return httpx.Response(200, json={
            "id": "r", "object": "response", "created_at": 0, "status": "completed", "model": "m", "parallel_tool_calls": False,
            "tool_choice": "auto", "tools": [],
            "output": [{"id": "m", "type": "message", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "text": json.dumps(body), "annotations": []}]}]})

    llm = LLM(Settings(_env_file=None, openai_api_key="k"))
    llm._client = openai.AsyncOpenAI(api_key="k", max_retries=0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)))
    return llm, seen


@pytest.mark.parametrize("shape", [Lessons, Scouting, Story, Review, ShotList, Listing])
def test_every_shape_is_sent_as_a_strict_schema(shape):
    llm, seen = llm_with((400, {"error": {"message": "stop here"}}))
    with pytest.raises(openai.BadRequestError):
        asyncio.run(llm.ask("system", "task", shape))
    sent = seen[0]["text"]["format"]
    assert sent["type"] == "json_schema" and sent["strict"] is True and seen[0]["instructions"] == "system"

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False and set(node["required"]) == set(node["properties"])
            assert "default" not in node
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(sent["schema"])


def test_a_broken_rule_is_sent_back_to_the_model():
    llm, seen = llm_with((200, {**GOOD, "next_experiment": "bad"}), (200, GOOD))

    def check(answer):
        if answer.next_experiment == "bad":
            raise BadOutput("no bad experiments")
    assert asyncio.run(llm.ask("s", "t", Lessons, check, fast=True)).next_experiment == "b"
    assert "no bad experiments" in seen[1]["input"][-1]["content"] and seen[0]["model"] == "gpt-5.4-mini"


@pytest.mark.parametrize(("status", "code", "text"), [
    (401, "invalid_api_key", "OPENAI_API_KEY"), (404, "model_not_found", "OPENAI_MODEL"), (429, "insufficient_quota", "out of credit")])
def test_account_problems_pause_the_run(status, code, text):
    llm, _ = llm_with((status, {"error": {"message": "x", "code": code, "type": code}}))
    with pytest.raises(SetupError, match=text):
        asyncio.run(llm.ask("s", "t", Lessons))


# --- Gemini ---
def limit(kind):
    return 429, [{"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [
        {"violations": [{"quotaId": f"GenerateRequests{kind}PerProjectPerModel-FreeTier"}]}, {"retryDelay": "12s"}]}}]


def gemini_with(*answers):
    seen, waits = [], []

    def handle(request):
        seen.append(json.loads(request.content))
        status, body = answers[min(len(seen), len(answers)) - 1]
        if status != 200:
            return httpx.Response(status, json=body)
        return httpx.Response(200, json={"id": "r", "object": "chat.completion", "created": 0, "model": "m", "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": body if isinstance(body, str) else json.dumps(body)}}]})

    async def sleep(seconds):
        waits.append(seconds)

    settings = Settings(_env_file=None, gemini_api_key="k")
    client = openai.AsyncOpenAI(api_key="k", base_url=gemini_text.URL, max_retries=0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)))
    llm = LLM(settings)
    llm._gemini = gemini_text.Gemini(settings, client, sleep)
    return llm, seen, waits


@pytest.mark.parametrize("shape", [Lessons, Scouting, Story, Review, ShotList, Listing])
def test_gemini_gets_the_whole_shape_in_place(shape):
    schema = gemini_text.flat_schema(shape)
    assert "$" not in json.dumps(schema) and schema["additionalProperties"] is False
    if shape is Story:
        line = schema["properties"]["parts"]["items"]["properties"]["dialogue"]["items"]
        assert "narrator" in line["properties"]["voice_role"]["enum"] and line["properties"]["display"]["description"]


def test_gemini_answers_when_there_is_no_openai_key():
    llm, seen, _ = gemini_with((200, "{cut off"), (200, {**GOOD, "next_experiment": "bad"}), (200, GOOD))

    def check(answer):
        if answer.next_experiment == "bad":
            raise BadOutput("no bad experiments")
    assert asyncio.run(llm.ask("s", "t", Lessons, check, fast=True)).next_experiment == "b"
    assert seen[0]["model"] == "gemini-3.5-flash-lite" and seen[0]["messages"][0] == {"role": "system", "content": "s"}
    assert "no bad experiments" in seen[2]["messages"][-1]["content"]


def test_gemini_waits_out_the_minute_limit_and_changes_model_at_the_daily_one():
    llm, seen, waits = gemini_with(limit("PerMinute"), limit("PerDay"), (200, GOOD))
    assert asyncio.run(llm.ask("s", "t", Lessons)).next_experiment == "b"
    assert [s["model"] for s in seen] == ["gemini-3.8-flash", "gemini-3.8-flash", "gemini-3.7-flash"] and waits == [13.0]
    asyncio.run(llm.ask("s", "t", Lessons))
    assert seen[-1]["model"] == "gemini-3.7-flash"


def test_a_busy_gemini_model_is_left_for_the_next_one():
    busy = 503, [{"error": {"code": 503, "message": "high demand"}}]
    llm, seen, waits = gemini_with(busy, busy, busy, (200, GOOD))
    assert asyncio.run(llm.ask("s", "t", Lessons)).next_experiment == "b"
    assert [s["model"] for s in seen] == ["gemini-3.8-flash"] * 3 + ["gemini-3.7-flash"] and waits == [5, 10]


def test_a_used_up_day_waits_for_the_next_one():
    llm, seen, _ = gemini_with(limit("PerDay"))
    for _ in range(2):
        with pytest.raises(QuotaError, match="used up") as stop:
            asyncio.run(llm.ask("s", "t", Lessons))
        assert 0 < stop.value.wait_minutes <= 25 * 60 + 6
    assert len(seen) == 3


@pytest.mark.parametrize(("answer", "error", "text"), [
    ((400, [{"error": {"code": 400, "message": "Please pass a valid API key", "status": "INVALID_ARGUMENT"}}]), SetupError, "GEMINI_API_KEY"),
    ((404, [{"error": {"code": 404, "message": "not found"}}]), SetupError, "GEMINI_MODELS"),
    ((503, [{"error": {"code": 503, "message": "overloaded"}}]), RuntimeError, "not answering")])
def test_gemini_problems_are_named(answer, error, text):
    llm, _, _ = gemini_with(answer)
    with pytest.raises(error, match=text):
        asyncio.run(llm.ask("s", "t", Lessons))
