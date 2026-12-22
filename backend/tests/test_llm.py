"""The real OpenAI client against canned HTTP answers."""
import asyncio
import json

import httpx
import openai
import pytest
from app.config import Settings
from app.errors import SetupError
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
