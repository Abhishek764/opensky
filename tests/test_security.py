"""Security regressions for agent approval and Hyprland input handoffs."""
import json

import pytest

from conftest import FakeClient, make_shot, reply, tool_call
from opensky import context, hyprland
from opensky.actions import Executor
from opensky.agent import Agent
from opensky.config import Config
from opensky.engine import Engine
from opensky.tools import ToolBox


@pytest.fixture
def window(monkeypatch):
    active = {"class": "editor", "address": "0x123", "pid": 7}
    monkeypatch.setattr(hyprland, "enabled", lambda: True)
    monkeypatch.setattr(hyprland, "_query", lambda name: active)
    monkeypatch.setattr(hyprland, "output", lambda: None)
    monkeypatch.setattr(hyprland, "_check_corner", lambda _: (42, 42))
    return active


@pytest.mark.parametrize("name,args", [("type_text", {"text": "private"}), ("press_keys", {"keys": ["enter"]})])
@pytest.mark.parametrize("change", [{"pid": 8}, {"address": "0x456"}, {"class": "opensky"}, {}])
def test_approval_applies_only_to_original_window(window, monkeypatch, name, args, change):
    sent = []
    monkeypatch.setattr(hyprland, "_run", lambda *a, **kw: sent.append(a))
    call = tool_call("a", name, json.dumps(dict(args, sensitive=True)))
    client = FakeClient([reply(calls=[call]), reply("Finished")])

    def approve(_):
        window.update(change)
        return True

    box = ToolBox(Executor(), capture=make_shot, sleep=lambda _: None)
    agent = Agent(client, "test", box, confirm=approve)
    result = agent.run("Use the editor")
    assert len(sent) == (0 if change else 1)
    if change:
        assert result == "Stopped."


def test_quick_command_checks_target_after_summon(window, monkeypatch):
    monkeypatch.setattr(hyprland, "_run", lambda *a, **kw: pytest.fail("sent to wrong window"))
    engine = Engine(Config(grab_selection=False), lambda _: None, lambda _: None)
    engine.capture_context({})
    window["pid"] += 1
    engine.quick = lambda _: Executor().press(["ctrl", "v"])
    with pytest.raises(hyprland.FailSafeException):
        engine.run_task({"text": "paste", "from_bar": True})


def test_shared_primary_requires_explicit_permission(window, monkeypatch):
    monkeypatch.delenv("OPENSKY_SHARED_PRIMARY", raising=False)
    engine = Engine(Config(grab_selection=True), lambda _: None, lambda _: None)
    monkeypatch.setattr(context, "grab_selection", lambda: pytest.fail("read shared text"))
    engine.capture_context({})
    assert "selection" not in engine.context
    monkeypatch.setenv("OPENSKY_SHARED_PRIMARY", "1")
    monkeypatch.setattr(context, "grab_selection", lambda: "sample")
    assert "Shared primary selection: 6 chars" in engine.capture_context({})
    engine.quick = lambda _: "Done"
    engine.run_task({"text": "paste"})
    assert "selection" not in engine.context


def test_pending_submission_cannot_steer_another_task():
    engine = Engine(Config(), lambda _: None, lambda _: None)
    engine.running = True
    with pytest.raises(RuntimeError, match="Another task started"):
        engine.run_task({"text": "paste", "new_task": True})
