import json
import queue
import time

import pytest

from conftest import FakeClient, FakeExecutor, make_shot, reply, tool_call
from opensky.agent import Agent
from opensky.config import Config
from opensky.engine import Engine, JsonOverlay
from opensky.tools import ToolBox


class Shell:
    """Plays the desktop shell: sends JSON lines, collects the engine's events."""

    def __init__(self, replies=(), cfg=None, confirm_all=False):
        self.events = queue.Queue()
        self.executor = FakeExecutor()
        self.client = FakeClient(replies)
        self.saved = []
        cfg = cfg or Config(provider="openai", model="m", api_key="sk-test", confirm_all_actions=confirm_all)

        def make_agent(engine):
            box = ToolBox(self.executor, capture=make_shot, overlay=JsonOverlay(engine.emit), sleep=lambda s: None)
            return Agent(self.client, "m", box, settle_seconds=0, confirm=engine.ask,
                         confirm_all=engine.cfg.confirm_all_actions, on_event=engine.on_agent_event)

        self.engine = Engine(cfg, self.events.put, make_agent, save=self.saved.append)

    def send(self, **msg):
        self.engine.handle_line(json.dumps(msg))

    def next(self, type_, timeout=5):
        while True:
            try:
                event = self.events.get(timeout=timeout)
            except queue.Empty:
                raise AssertionError(f"engine sent no {type_!r} event") from None
            if event["type"] == type_:
                return event

    def reply_to(self, id_):
        event = self.next("reply")
        assert event["id"] == id_
        return event


def test_task_clicks_and_finishes_with_the_answer():
    shell = Shell([
        reply(calls=[tool_call("1", "click", json.dumps({"x": 10, "y": 20}))]),
        reply("Done, I clicked it."),
    ])
    shell.send(type="task.run", text="click the button")
    assert shell.next("working")["on"] is True
    assert shell.next("finished")["answer"] == "Done, I clicked it."
    assert shell.executor.calls[0][:3] == ("click", 20, 40)  # screenshot was half size


def test_overlay_drawing_reaches_the_shell_in_screen_pixels():
    shell = Shell([
        reply(calls=[tool_call("1", "point", json.dumps({"x": 5, "y": 5, "label": "Here"}))]),
        reply("See the arrow."),
    ])
    shell.send(type="task.run", text="where is it")
    event = shell.next("overlay")
    assert event == {"type": "overlay", "op": "point", "args": {"x": 10, "y": 10, "label": "Here"}}
    shell.next("finished")


def test_sensitive_action_waits_for_the_user_and_can_be_denied():
    shell = Shell([
        reply(calls=[tool_call("1", "type_text", json.dumps({"text": "hello"}))]),
        reply("Okay, I won't."),
    ], confirm_all=True)
    shell.send(type="task.run", text="type hello")
    assert "hello" in shell.next("confirm")["text"]
    shell.send(type="task.confirm", ok=False)
    shell.next("finished")
    assert shell.executor.calls == []


def test_allowed_action_runs():
    shell = Shell([
        reply(calls=[tool_call("1", "type_text", json.dumps({"text": "hello"}))]),
        reply("Typed."),
    ], confirm_all=True)
    shell.send(type="task.run", text="type hello")
    shell.next("confirm")
    shell.send(type="task.confirm", ok=True)
    shell.next("finished")
    assert shell.executor.calls == [("type", "hello")]


def test_requests_get_replies_and_failures_do_not_kill_the_engine():
    shell = Shell()
    shell.send(type="nope", id=1)
    assert shell.reply_to(1)["ok"] is False
    shell.engine.handle_line("{not json")
    assert "Bad message" in shell.next("error")["text"]
    shell.send(type="hello", id=2)
    assert shell.reply_to(2)["ok"] is True


def test_saving_settings_puts_the_key_in_the_keychain_not_the_config(no_keychain):
    shell = Shell(cfg=Config(provider="openai"))
    shell.send(type="settings.save", id=1, provider="gemini", model="", api_key="AIza-secret", mouse_speed="fast")
    result = shell.reply_to(1)
    assert result["ok"] is True and result["result"]["ready"] is True
    assert no_keychain == {"gemini": "AIza-secret"}
    saved = shell.saved[-1]
    assert saved.provider == "gemini" and saved.api_key is None
    assert saved.mouse_speed == 0.15  # unreadable value keeps the old one


def test_new_shortcut_is_saved_and_reregistered():
    shell = Shell()
    registered = []
    shell.engine.on_saved = lambda cfg: registered.append(cfg.hotkey)
    shell.send(type="settings.save", id=1, provider="openai", hotkey="<CTRL>+<shift>+o")
    assert shell.reply_to(1)["ok"] is True
    assert registered == ["<ctrl>+<shift>+o"]


@pytest.mark.parametrize("bad", [
    {"provider": "nobody"},
    {"provider": "openai", "base_url": "file:///etc/passwd"},
    {"provider": "openai", "hotkey": "o"},
    {"provider": "openai", "hotkey": "<ctrl>+<alt>"},
    {"provider": "openai", "hotkey": "<ctrl>+<nope>"},
    {"provider": "gemini", "base_url": "ftp://example.com"},
])
def test_bad_settings_are_refused(bad):
    shell = Shell()
    before = vars(shell.engine.cfg).copy()
    shell.send(type="settings.save", id=1, **bad)
    assert shell.reply_to(1)["ok"] is False
    assert shell.saved == []
    assert vars(shell.engine.cfg) == before


def test_settings_list_plans_first_and_flag_saved_keys(no_keychain):
    no_keychain["groq"] = "gsk"
    shell = Shell()
    shell.send(type="settings.get", id=1)
    providers = shell.reply_to(1)["result"]["providers"]
    assert [p["kind"] for p in providers[:3]] == ["plan", "plan", "plan"]
    by_id = {p["id"]: p for p in providers}
    assert by_id["groq"]["has_key"] is True and by_id["openai"]["has_key"] is False
    assert "installed" in by_id["chatgpt"]


def test_no_model_configured_says_so_instead_of_running():
    shell = Shell(cfg=Config(provider="openai"))
    shell.send(type="task.run", text="anything")
    assert "Settings" in shell.next("status")["text"]
    assert shell.next("finished")["answer"] == ""
    assert shell.client.requests == []


def test_switching_provider_closes_the_old_client_and_warms_the_new_one(no_keychain):
    shell = Shell()
    warmed, closed = [], []
    shell.client.warm = lambda: warmed.append(True)
    shell.client.close = lambda: closed.append(True)
    shell.engine.prewarm()
    shell.send(type="settings.save", id=1, provider="gemini", api_key="AIza")
    assert shell.reply_to(1)["ok"] is True
    assert closed == [True]
    deadline = time.monotonic() + 2
    while not warmed and time.monotonic() < deadline:  # warm-up runs on its own thread
        time.sleep(0.01)
    assert warmed


def test_saving_settings_mid_task_keeps_stop_working_and_rebuilds_after(no_keychain):
    shell = Shell([
        reply(calls=[tool_call("1", "type_text", json.dumps({"text": "hello"}))]),
        reply("Still here."),
    ], confirm_all=True)
    closed = []
    shell.client.close = lambda: closed.append(True)

    shell.send(type="task.run", text="type hello")
    shell.next("confirm")  # the task is now blocked waiting for Allow/Deny
    running_agent = shell.engine.agent

    shell.send(type="settings.save", id=1, provider="gemini", api_key="AIza")
    assert shell.reply_to(1)["ok"] is True
    assert shell.engine.agent is running_agent  # not dropped from under the task
    assert closed == []  # its client stays open until the task ends

    shell.send(type="task.stop", why="Stopped")
    assert shell.next("finished")["answer"] == "Stopped."
    assert shell.executor.calls == []  # the reviewed action never ran

    assert closed == [True]  # rebuilt with the new provider once the task ended
    assert shell.engine.agent is not None and shell.engine.agent is not running_agent
    history = json.dumps(shell.engine.agent.messages)
    assert "type hello" in history  # the conversation survives the rebuild

    shell.send(type="task.run", text="are you there")
    assert shell.next("finished")["answer"] == "Still here."
    sent = json.dumps(shell.client.requests[-1]["messages"])
    assert "type hello" in sent and "are you there" in sent


def test_simple_commands_are_answered_without_the_model():
    shell = Shell()
    shell.engine.quick = lambda text: "Opened chrome." if text == "open chrome" else None
    shell.send(type="task.run", text="open chrome")
    assert shell.next("finished")["answer"] == "Opened chrome."
    assert shell.client.requests == []
