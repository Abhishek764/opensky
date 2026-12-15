import json
import logging

from conftest import FakeClient, make_shot, reply, tool_call

from opensky.agent import Agent
from opensky.tools import ToolBox


def make_agent(client, executor, overlay=None, **kw):
    shots = []

    def capture():
        shots.append(make_shot())
        return shots[-1]

    box = ToolBox(executor, capture=capture, overlay=overlay, sleep=lambda s: None)
    return Agent(client, "test-model", box, **kw), shots


def test_answers_without_tools(executor):
    client = FakeClient([reply("Hello!")])
    agent, shots = make_agent(client, executor)
    assert agent.run("hi") == "Hello!"
    assert len(shots) == 1  # the first message carries a screenshot
    first = client.requests[0]["messages"][1]["content"]
    assert any(p["type"] == "image_url" for p in first)


def test_clicks_in_real_pixels_and_looks_again(executor):
    client = FakeClient(
        [
            reply(calls=[tool_call("c1", "click", json.dumps({"x": 10, "y": 20}))]),
            reply("Clicked it."),
        ]
    )
    agent, shots = make_agent(client, executor)
    assert agent.run("click the thing") == "Clicked it."
    assert executor.calls == [("click", 20, 40, "left", 1)]  # scale 2.0
    assert len(shots) == 2  # automatic screenshot after acting
    second = client.requests[1]["messages"]
    assert second[-2] == {"role": "tool", "tool_call_id": "c1", "content": "click at (10, 20)."}
    assert second[-1]["role"] == "user"


def test_several_actions_in_one_turn(executor):
    calls = [
        tool_call("a", "click", '{"x": 1, "y": 1}'),
        tool_call("b", "type_text", '{"text": "hello"}'),
        tool_call("c", "press_keys", '{"keys": ["enter"]}'),
    ]
    client = FakeClient([reply(calls=calls), reply("Done")])
    agent, shots = make_agent(client, executor)
    agent.run("search hello")
    assert [c[0] for c in executor.calls] == ["click", "type", "press"]
    assert len(shots) == 2  # one look after the whole batch, not one per action


def test_sensitive_action_declined(executor):
    client = FakeClient(
        [
            reply(calls=[tool_call("s", "click", '{"x": 5, "y": 5, "sensitive": true, "reason": "send"}')]),
            reply("OK, I won't send it."),
        ]
    )
    asked = []
    agent, _ = make_agent(client, executor, confirm=lambda d: asked.append(d) or False)
    agent.run("send it")
    assert executor.calls == []
    assert "send" in asked[0]
    tool_msg = [m for m in client.requests[1]["messages"] if m.get("role") == "tool"][0]
    assert "declined" in tool_msg["content"]


def test_sensitive_action_without_confirm_is_refused(executor):
    client = FakeClient([reply(calls=[tool_call("s", "press_keys", '{"keys": ["shift", "delete"]}')]), reply("ok")])
    agent, _ = make_agent(client, executor)
    agent.run("delete forever")
    assert executor.calls == []


def test_bad_arguments_reported_to_model(executor):
    client = FakeClient([reply(calls=[tool_call("x", "click", "{not json")]), reply("sorry")])
    agent, _ = make_agent(client, executor)
    agent.run("go")
    tool_msg = [m for m in client.requests[1]["messages"] if m.get("role") == "tool"][0]
    assert tool_msg["content"].startswith("Error: bad arguments")


def test_actions_marked_done_finish_the_task_without_another_look(executor):
    client = FakeClient([reply("Opened it.", calls=[tool_call("a", "click", '{"x": 1, "y": 1}')], done=True)])
    agent, _ = make_agent(client, executor)
    assert agent.run("open it") == "Opened it."
    assert executor.calls[0][0] == "click"
    assert len(client.requests) == 1  # no second model turn just to say it is finished


def test_a_failed_action_is_checked_even_when_marked_done(executor):
    def boom(*a, **k):
        raise RuntimeError("no display")

    executor.click = boom
    client = FakeClient([reply("Opened it.", calls=[tool_call("a", "click", '{"x": 1, "y": 1}')], done=True),
                         reply("That click failed.")])
    agent, _ = make_agent(client, executor)
    assert agent.run("open it") == "That click failed."
    assert len(client.requests) == 2


def test_tool_exception_reported_to_model(executor):
    def boom(*a, **k):
        raise RuntimeError("no display")

    executor.click = boom
    client = FakeClient([reply(calls=[tool_call("x", "click", '{"x":1,"y":1}')]), reply("hmm")])
    agent, _ = make_agent(client, executor)
    agent.run("go")
    tool_msg = [m for m in client.requests[1]["messages"] if m.get("role") == "tool"][0]
    assert "RuntimeError: no display" in tool_msg["content"]


def test_old_screenshots_pruned(executor):
    script = [reply(calls=[tool_call(f"c{i}", "click", '{"x":1,"y":1}')]) for i in range(4)] + [reply("done")]
    client = FakeClient(script)
    agent, _ = make_agent(client, executor, keep_screenshots=2)
    agent.run("go")
    last = client.requests[-1]["messages"]
    with_images = [m for m in last if isinstance(m.get("content"), list) and any(p["type"] == "image_url" for p in m["content"])]
    assert len(with_images) == 2


def test_stop_answers_every_tool_call(executor):
    agent_box = {}

    def click(*a, **k):
        agent_box["agent"].stop()  # user hits stop during the first action

    executor.click = click
    calls = [tool_call("a", "click", '{"x":1,"y":1}'), tool_call("b", "click", '{"x":2,"y":2}')]
    client = FakeClient([reply(calls=calls), reply("next run")])
    agent, _ = make_agent(client, executor)
    agent_box["agent"] = agent
    assert agent.run("go") == "Stopped."
    replied = {m["tool_call_id"] for m in agent.messages if m.get("role") == "tool"}
    assert replied == {"a", "b"}
    # The conversation stays valid for the next request.
    assert agent.run("again", look=False) == "next run"


def test_step_limit(executor):
    script = [reply(calls=[tool_call(f"c{i}", "wait", '{"seconds": 0}')]) for i in range(3)]
    agent, _ = make_agent(FakeClient(script), executor, max_steps=3)
    assert "step limit" in agent.run("loop forever")


def test_context_included(executor):
    client = FakeClient([reply("ok")])
    agent, _ = make_agent(client, executor)
    agent.run("summarise", {"window": "Report.docx - Word", "selection": "Q3 revenue rose"}, look=False)
    text = client.requests[0]["messages"][1]["content"][0]["text"]
    assert "Report.docx - Word" in text and "Q3 revenue rose" in text


def _texts(message):
    content = message.get("content") or ""
    if isinstance(content, str):
        return content
    return " ".join(p.get("text", "") for p in content if p.get("type") == "text")


def test_what_the_user_says_mid_task_reaches_the_next_turn(executor):
    client = FakeClient([reply(calls=[tool_call("a", "click", '{"x": 1, "y": 1}')]), reply("Made it red.")])
    agent, _ = make_agent(client, executor)
    real_click = executor.click

    def click_and_hear(*a):
        real_click(*a)
        agent.steer("actually make it red")

    executor.click = click_and_hear
    assert agent.run("make the title bigger") == "Made it red."
    heard = [m for m in client.requests[1]["messages"] if "actually make it red" in _texts(m)]
    assert len(heard) == 1 and heard[0]["role"] == "user"


def test_user_taking_over_pauses_the_batch_then_it_looks_again_and_goes_on(executor):
    now = [0.0]
    client = FakeClient(
        [
            reply(calls=[tool_call("a", "click", '{"x": 1, "y": 1}'), tool_call("b", "type_text", '{"text": "hi"}')]),
            reply("Done."),
        ]
    )
    shots = []

    def capture():
        shots.append(make_shot())
        return shots[-1]

    box = ToolBox(executor, capture=capture, sleep=lambda s: now.__setitem__(0, now[0] + s))
    agent = Agent(client, "test-model", box, clock=lambda: now[0])
    real_click = executor.click

    def click_then_user_grabs_mouse(*a):
        real_click(*a)
        agent.hold(1.5)

    executor.click = click_then_user_grabs_mouse
    assert agent.run("say hi") == "Done."
    assert [c[0] for c in executor.calls] == ["click"]  # the typing waited for the user
    assert now[0] >= 1.5  # and the agent waited until they were quiet
    second = client.requests[1]["messages"]
    skipped = [m for m in second if m.get("tool_call_id") == "b"]
    assert "took over" in skipped[0]["content"]
    assert "used the computer" in _texts(second[-1])
    assert any(p["type"] == "image_url" for p in second[-1]["content"])  # a fresh look after the pause


def test_stop_ends_a_pause(executor):
    client = FakeClient([reply(calls=[tool_call("a", "click", '{"x": 1, "y": 1}')])])
    box = ToolBox(executor, capture=make_shot, sleep=lambda s: agent.stop())
    agent = Agent(client, "test-model", box, clock=lambda: 0.0)
    executor.click = lambda *a: agent.hold(5)
    assert agent.run("click") == "Stopped."


def test_each_step_logs_where_its_time_went(executor, caplog):
    now = [0.0]
    client = FakeClient(
        [
            reply(calls=[tool_call("a", "click", '{"x": 1, "y": 1}')]),
            reply("Clicked it."),
        ]
    )
    real_create = client.chat.completions.create

    def slow_create(**kwargs):
        now[0] += 1.25  # the model thinking
        return real_create(**kwargs)

    client.chat.completions.create = slow_create
    real_click = executor.click

    def slow_click(*a, **k):
        now[0] += 0.3  # the action itself
        real_click(*a, **k)

    executor.click = slow_click

    def capture():
        now[0] += 0.09  # taking the screenshot
        return make_shot()

    box = ToolBox(executor, capture=capture, sleep=lambda s: now.__setitem__(0, now[0] + s))
    agent = Agent(client, "test-model", box, clock=lambda: now[0])
    with caplog.at_level(logging.INFO, logger="opensky.agent"):
        assert agent.run("click the thing") == "Clicked it."
    lines = [r.getMessage() for r in caplog.records if r.name == "opensky.agent"]
    assert lines == [
        "step 1: model 1.25 s, actions 0.30 s, settle 0.35 s, screenshot 0.09 s",
        "step 2: model 1.25 s, actions 0.00 s, settle 0.00 s, screenshot 0.00 s",
    ]


def test_custom_instructions_join_the_system_prompt(executor):
    client = FakeClient([reply("Namaste.")])
    box = ToolBox(executor, capture=make_shot, sleep=lambda s: None)
    agent = Agent(client, "test-model", box, instructions="Answer in Hindi.")
    agent.run("hi")
    assert "Answer in Hindi." in client.requests[0]["messages"][0]["content"]
