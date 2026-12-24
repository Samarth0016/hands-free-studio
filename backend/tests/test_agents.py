"""The LangChain agents with the real Gemini and OpenAI clients, against a local server with canned answers."""
import asyncio
import json
import threading
from datetime import UTC, datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from app import model_usage
from app.agents import Agents, BadOutput
from app.config import Settings
from app.db import DB
from app.errors import QuotaError, SetupError, pause
from app.schemas import Lessons, Listing, Review, Scenes, Scouting, Script
from langchain.agents.structured_output import ProviderStrategy

GOOD = {"what_works": ["a"], "what_to_avoid": [], "next_experiment": "b"}
BAD = {**GOOD, "next_experiment": "bad"}
SHAPES = [Lessons, Scouting, Script, Review, Scenes, Listing]
MODELS = "first,second,third"
CUT_OFF = 0, None


def failure(code, message="x", status="UNAVAILABLE", **more):
    return code, {"error": {"code": code, "message": message, "status": status, **more}}


def limit(kind):
    return failure(429, "You exceeded your current quota", "RESOURCE_EXHAUSTED", details=[
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": f"GenerateRequests{kind}PerProjectPerModel-FreeTier"}]}])


@pytest.fixture
def server(monkeypatch):
    """Set server.answers to what the models say. server.seen holds (model, request) for each call."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            gemini = "/models/" in self.path
            http.seen.append((self.path.split("/models/")[1].split(":")[0] if gemini else body["model"], body))
            status, answer = http.answers.pop(0) if len(http.answers) > 1 else http.answers[0]
            if not status:
                return self.connection.close()
            if status == 200:
                text = answer if isinstance(answer, str) else json.dumps(answer)
                answer = {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": "STOP"}]} if gemini else {
                    "id": "r", "object": "response", "created_at": 0, "status": "completed", "model": "m", "parallel_tool_calls": False,
                    "tool_choice": "auto", "tools": [], "output": [{
                        "id": "m", "type": "message", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "text": text, "annotations": []}]}]}
            data = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    http.seen, http.answers, http.waits = [], [], []
    threading.Thread(target=http.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{http.server_port}"
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", url)
    monkeypatch.setenv("OPENAI_BASE_URL", url)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    really_sleep = asyncio.sleep

    async def sleep(seconds, *_):
        if seconds >= 1:
            http.waits.append(seconds)
        await really_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    yield http
    http.shutdown()


def ask(check=None, shape=Lessons, fast=False, **keys):
    return asyncio.run(Agents(Settings(_env_file=None, gemini_models=MODELS, **(keys or {"gemini_api_key": "k"}))).ask("the prompt", "the task", shape, check, fast))


def no_bad_experiments(answer):
    if answer.next_experiment == "bad":
        raise BadOutput("no bad experiments")


@pytest.mark.parametrize("shape", SHAPES)
def test_every_shape_is_strict(shape):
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
    walk(ProviderStrategy(shape, strict=True).to_model_kwargs()["response_format"]["json_schema"]["schema"])


def test_gemini_gets_the_prompt_the_task_and_the_shape(server):
    server.answers = [(200, GOOD)]
    assert ask(fast=True).next_experiment == "b"
    model, body = server.seen[0]
    assert model == "gemini-3.5-flash-lite" and body["systemInstruction"]["parts"][0]["text"] == "the prompt"
    assert body["contents"][0]["parts"][0]["text"] == "the task"
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert set(body["generationConfig"]["responseJsonSchema"]["properties"]) == set(GOOD)


@pytest.mark.parametrize("keys", [{"gemini_api_key": "k"}, {"openai_api_key": "k"}])
def test_an_agent_can_look_at_pictures(server, keys):
    server.answers = [(200, GOOD)]
    task = [{"type": "text", "text": "look"}, {"type": "image", "base64": "AAAA1234", "mime_type": "image/jpeg"}]
    asyncio.run(Agents(Settings(_env_file=None, gemini_models=MODELS, **keys)).ask("the prompt", task, Lessons))
    sent = json.dumps(server.seen[0][1])
    assert '"look"' in sent and "AAAA1234" in sent and "image/jpeg" in sent


def test_a_broken_rule_goes_back_to_the_agent(server):
    server.answers = [(200, BAD), (200, GOOD)]
    assert ask(no_bad_experiments).next_experiment == "b"
    assert "no bad experiments" in server.seen[1][1]["contents"][-1]["parts"][0]["text"] and len(server.seen) == 2


def test_an_agent_that_keeps_breaking_a_rule_is_stopped(server):
    server.answers = [(200, BAD)]
    with pytest.raises(RuntimeError, match="after 3 tries: no bad experiments"):
        ask(no_bad_experiments)
    assert len(server.seen) == 3


def test_a_cut_off_answer_is_asked_for_again(server):
    server.answers = [(200, "{cut off"), (200, GOOD)]
    assert ask().next_experiment == "b"


def test_the_next_model_takes_over_from_a_busy_one(server):
    server.answers = [failure(503), limit("PerMinute"), failure(503), (200, GOOD)]
    assert ask().next_experiment == "b"
    assert [model for model, _ in server.seen] == ["first"] * 3 + ["second"] and len(server.waits) == 2


def test_a_broken_connection_is_tried_again_and_then_a_reason_to_wait(server):
    server.answers = [CUT_OFF, (200, GOOD)]
    assert ask().next_experiment == "b" and len(server.waits) == 1
    server.answers = [CUT_OFF]
    with pytest.raises(QuotaError, match="overloaded"):
        ask()


def test_no_internet_is_a_reason_to_wait(server, monkeypatch):
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", "http://127.0.0.1:9")
    with pytest.raises(Exception) as caught:
        ask()
    assert pause(caught.value) == ("No internet connection right now", 5)


def test_a_used_up_model_is_left_at_once(server):
    server.answers = [limit("PerDay"), (200, GOOD)]
    assert ask().next_experiment == "b"
    assert [model for model, _ in server.seen] == ["first", "second"] and not server.waits


@pytest.mark.parametrize(("answer", "error", "text", "calls"), [
    (limit("PerDay"), QuotaError, "used up. Google gives new ones at (12|1):30 PM$", 3),
    (failure(400, "API key not valid. Please pass a valid API key.", "INVALID_ARGUMENT"), SetupError, "GEMINI_API_KEY", 1),
    (failure(403, "denied", "PERMISSION_DENIED"), SetupError, "GEMINI_API_KEY", 1),
    (failure(404, "not found", "NOT_FOUND"), SetupError, "GEMINI models", 3),
    (failure(503, "high demand"), QuotaError, "overloaded", 9)])
def test_gemini_problems_are_named(server, answer, error, text, calls):
    server.answers = [answer]
    with pytest.raises(error, match=text):
        ask()
    assert len(server.seen) == calls


def test_openai_is_used_when_it_has_a_key(server):
    server.answers = [(200, BAD), (200, GOOD)]
    assert ask(no_bad_experiments, openai_api_key="k", gemini_api_key="k").next_experiment == "b"
    model, body = server.seen[0]
    assert model == "gpt-6.2-sol" and body["text"]["format"]["strict"] is True and body["store"] is False


@pytest.mark.parametrize(("status", "code", "text"), [
    (401, "invalid_api_key", "OPENAI_API_KEY"), (404, "model_not_found", "OPENAI models"), (429, "insufficient_quota", "out of credit")])
def test_openai_account_problems_pause_the_run(server, status, code, text):
    server.answers = [(status, {"error": {"message": "x", "code": code, "type": code}})]
    with pytest.raises(SetupError, match=text):
        ask(openai_api_key="k")
    assert len(server.seen) == 1


def test_usage_records_the_rate_limited_model_and_the_fallback_that_answered(server, tmp_path):
    server.answers = [limit("PerDay"), (200, GOOD)]
    db = DB(tmp_path / "usage.db")
    settings = Settings(_env_file=None, gemini_api_key="k", gemini_models=MODELS)
    agents = Agents(settings, partial(model_usage.record, db, "text"))

    assert asyncio.run(agents.ask("the prompt", "the task", Lessons)).next_experiment == "b"
    activity = model_usage.snapshot(db, datetime.now(UTC))
    assert activity["latest"] == {"text": "second"}
    assert activity["models"] == [
        {"mode": "text", "model": "second", "responses": 1, "limited": 0},
        {"mode": "text", "model": "first", "responses": 0, "limited": 1},
    ]
