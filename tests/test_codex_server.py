import json

import pytest

from conftest import FakeExecutor, make_shot
from opensky.agent import Agent
from opensky.codex_server import CodexClient
from opensky.tools import ToolBox


class FakeServer:
    """Stands in for `codex app-server`: records what OpenSky sends, plays back replies."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.threads = []
        self.turns = []
        self.closed = False

    def call(self, method, params):
        assert method == "thread/start"
        self.threads.append(params)
        return {"thread": {"id": f"t{len(self.threads)}"}}

    def turn(self, params):
        self.turns.append(params)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def close(self):
        self.closed = True


def click(x, y):
    return json.dumps({"say": "", "calls": [{"name": "click", "arguments_json": json.dumps({"x": x, "y": y})}]})


def make(servers):
    client = CodexClient(connect=lambda: servers.pop(0))
    executor = FakeExecutor()
    box = ToolBox(executor, capture=make_shot, sleep=lambda s: None)
    return Agent(client, "", box, settle_seconds=0), executor


def texts(turn):
    return " ".join(p["text"] for p in turn["input"] if p["type"] == "text")


def test_steps_share_one_thread_and_send_only_whats_new():
    server = FakeServer([click(10, 20), json.dumps({"say": "Done.", "calls": []})])
    agent, executor = make([server])
    assert agent.run("press the button") == "Done."
    assert executor.calls[0][:3] == ("click", 20, 40)

    assert len(server.threads) == 1
    instructions = server.threads[0]["baseInstructions"]
    assert "- click:" in instructions and "arguments_json" in instructions
    first, second = server.turns
    assert first["threadId"] == second["threadId"] == "t1"
    assert "press the button" in texts(first)
    assert first["input"][-1]["type"] == "image" and first["input"][-1]["url"].startswith("data:image/jpeg")
    assert "RESULT" in texts(second) and "press the button" not in texts(second)
    assert second["input"][-1]["type"] == "image"


def test_new_chat_starts_a_new_thread():
    server = FakeServer([json.dumps({"say": "Hi.", "calls": []}), json.dumps({"say": "Hello again.", "calls": []})])
    agent, _ = make([server])
    agent.run("hi")
    agent.reset()
    agent.run("hi again")
    assert [t["threadId"] for t in server.turns] == ["t1", "t2"]


def test_a_failed_turn_is_reported_and_the_next_step_starts_clean():
    broken = FakeServer([RuntimeError("ChatGPT: usage limit reached")])
    fresh = FakeServer([json.dumps({"say": "Back.", "calls": []})])
    agent, _ = make([broken, fresh])
    with pytest.raises(RuntimeError, match="usage limit"):
        agent.run("first")
    assert broken.closed
    assert agent.run("second") == "Back."
    assert len(fresh.threads) == 1


@pytest.mark.parametrize("url", ["https://example.com/a.png", "file:///C:/secret.png"])
def test_only_screenshots_are_attached_never_links(url):
    server = FakeServer([json.dumps({"say": "ok", "calls": []})])
    client = CodexClient(connect=lambda: server)
    message = {"role": "user", "content": [{"type": "text", "text": "look"}, {"type": "image_url", "image_url": {"url": url}}]}
    client.chat.completions.create(model=None, messages=[{"role": "system", "content": "s"}, message], tools=[])
    assert [p["type"] for p in server.turns[0]["input"]] == ["text"]


def test_the_conversation_can_start_before_the_first_task():
    server = FakeServer([json.dumps({"say": "Hi.", "calls": []})])
    agent, _ = make([server])
    agent.client.warm(agent.model, agent.messages, agent.toolbox.schemas())
    assert len(server.threads) == 1  # started while idle
    assert agent.run("hello") == "Hi."
    assert len(server.threads) == 1  # the first task did not wait for another
    assert "hello" in texts(server.turns[0])
