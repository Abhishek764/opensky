import json
import logging
import re
from types import SimpleNamespace

from conftest import FakeClient, FakeTime, make_shot, reply, tool_call

from opensky.agent import Agent
from opensky.knowledge import KnowledgeBase
from opensky.permissions import PermissionAllowList
from opensky.tools import ToolBox, ToolResult


def _images(request) -> int:
    return sum(p.get("type") == "image_url" for m in request["messages"] if isinstance(m.get("content"), list)
               for p in m["content"])


def make_agent(client, executor, overlay=None, **kw):
    shots = []

    def capture():
        shots.append(make_shot())
        return shots[-1]

    time = FakeTime()
    box = ToolBox(executor, capture=capture, overlay=overlay, sleep=time.sleep, clock=time.clock)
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
    assert _images(client.requests[1]) == 2  # the first look, and an automatic one after acting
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
    assert _images(client.requests[1]) == 2  # one look after the whole batch, not one per action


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


def test_review_shows_where_the_click_would_land(executor, overlay):
    client = FakeClient([reply(calls=[tool_call("s", "click", '{"x": 5, "y": 6, "sensitive": true, "reason": "send"}')]),
                         reply("ok")])
    seen = []
    agent, _ = make_agent(client, executor, overlay, confirm=lambda d: seen.extend(overlay.calls) or True)
    agent.run("send it")
    assert seen == [("point", 10, 12, "send")]  # on screen before the user decides
    assert executor.calls == [("click", 10, 12, "left", 1)]


def test_sensitive_action_without_confirm_is_refused(executor):
    client = FakeClient([reply(calls=[tool_call("s", "press_keys", '{"keys": ["shift", "delete"]}')]), reply("ok")])
    agent, _ = make_agent(client, executor)
    agent.run("delete forever")
    assert executor.calls == []


def test_unapproved_terminal_command_is_refused_before_execution(executor, monkeypatch):
    ran = []
    monkeypatch.setattr("opensky.terminal.subprocess.run", lambda *a, **kw: ran.append((a, kw)))
    client = FakeClient([
        reply(calls=[tool_call("t", "terminal", '{"command":["python","-c","print(1)"]}')]),
        reply("I need approval to run that command."),
    ])
    agent, _ = make_agent(client, executor)

    assert agent.run("run this command") == "I need approval to run that command."
    assert ran == []
    assert "declined" in next(m["content"] for m in client.requests[1]["messages"] if m.get("role") == "tool")


def test_approved_sensitive_terminal_command_runs_as_argv(executor, monkeypatch):
    ran = []

    def run(command, **kwargs):
        ran.append((command, kwargs))
        return SimpleNamespace(returncode=0, stdout="finished\n", stderr="")

    monkeypatch.setattr("opensky.terminal.subprocess.run", run)
    approved = []
    client = FakeClient([reply("Command finished.", calls=[tool_call(
        "t", "terminal", '{"command":["python","-c","print(1)"],"sensitive":true,"reason":"Run the requested script"}'
    )], done=True)])
    agent, _ = make_agent(client, executor, confirm=lambda description: approved.append(description) or True)

    assert agent.run("run a script") == "Command finished."
    assert "Run the requested script" in approved[0]
    assert ran[0][0] == ["python", "-c", "print(1)"]
    assert ran[0][1]["shell"] is False
    assert "finished" in next(m["content"] for m in agent.messages if m.get("role") == "tool")


def test_recoverable_terminal_change_runs_without_approval(executor, monkeypatch):
    ran = []
    monkeypatch.setattr("opensky.terminal.subprocess.run", lambda command, **kwargs: (
        ran.append((command, kwargs)) or SimpleNamespace(returncode=0, stdout="", stderr="")
    ))
    client = FakeClient([reply("Created the directory.", calls=[tool_call(
        "t", "terminal", '{"command":["mkdir","new-folder"]}'
    )], done=True)])
    agent, _ = make_agent(client, executor)  # no confirmation callback is provided

    assert agent.run("create a folder named new-folder") == "Created the directory."
    assert ran[0][0] == ["mkdir", "new-folder"]


def test_model_gets_knowledge_on_task_start_and_after_terminal_updates(executor, tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    updated = "# Projects\n\nThe Atlas desktop project uses Electron.\n"
    command = ["opensky-knowledge", "write", "projects.md", updated]
    client = FakeClient([
        reply(calls=[tool_call("k", "terminal", json.dumps({"command": command}))]),
        reply("I have the updated project context.", calls=[tool_call("review", "review_knowledge", '{"facts":[]}')], done=True),
    ])
    agent, _ = make_agent(client, executor, knowledge=knowledge)
    agent.toolbox.knowledge = knowledge

    assert agent.run("continue the project") == "I have the updated project context."
    first = _texts(client.requests[0]["messages"][1])
    second = _texts(client.requests[1]["messages"][-1])
    assert "[Persistent knowledge for this task]" in first
    assert "The Atlas desktop project uses Electron." in second
    assert "review_knowledge" in {tool["function"]["name"] for tool in client.requests[0]["tools"]}


def test_user_redirection_refreshes_relevant_knowledge(executor, tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    knowledge.write("projects.md", "# Projects\n\nThe Atlas desktop app uses Electron.\n")
    knowledge.write("tools.md", "# Tools\n\nThe Calendar integration uses CalDAV.\n")
    client = FakeClient([
        reply(calls=[tool_call("click", "click", '{"x":1,"y":1}')]),
        reply("I checked Calendar.", calls=[tool_call("review", "review_knowledge", '{"facts":[]}')], done=True),
    ])
    agent, _ = make_agent(client, executor, knowledge=knowledge)
    real_click = executor.click

    def click_and_redirect(*args):
        real_click(*args)
        agent.steer("Actually, inspect the Calendar integration.")

    executor.click = click_and_redirect
    assert agent.run("Inspect the Atlas desktop project.") == "I checked Calendar."

    first = _texts(client.requests[0]["messages"][1])
    second = "\n".join(_texts(message) for message in client.requests[1]["messages"])
    assert "The Atlas desktop app uses Electron." in first
    assert "The Calendar integration uses CalDAV." not in first
    assert "The Calendar integration uses CalDAV." in second


def test_completion_gate_requires_a_knowledge_review_and_saves_confirmed_learning(executor, tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    client = FakeClient([
        reply("Done."),  # OpenSky returns control for the required review
        reply("Done.", calls=[tool_call("review", "review_knowledge", json.dumps({"facts": [{
            "category": "preference",
            "fact": "Prefers concise task updates.",
            "source": "user_stated",
            "evidence": "The user asks for a short progress update.",
        }]}))], done=True),
    ])
    agent, _ = make_agent(client, executor, knowledge=knowledge)

    assert agent.run("The user asks for a short progress update.") == "Done."
    assert len(client.requests) == 2
    assert "Before ending this task, review" in client.requests[1]["messages"][-1]["content"]
    assert "Prefers concise task updates." in knowledge.read("preferences.md")


def test_knowledge_review_rejects_unverifiable_claims(executor, tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    client = FakeClient([
        reply("Done."),
        reply("Done.", calls=[tool_call("review", "review_knowledge", json.dumps({"facts": [{
            "category": "user",
            "fact": "The user prefers dark mode.",
            "source": "user_stated",
            "evidence": "The user confirmed that dark mode is preferred.",
        }]}))], done=True),
    ])
    agent, _ = make_agent(client, executor, knowledge=knowledge)

    assert agent.run("Finish this task.") == "Done."
    assert "The user prefers dark mode." not in knowledge.read("user.md")
    review_result = next(message["content"] for message in agent.messages if message.get("role") == "tool")
    assert "confirmation quote was not found" in review_result


def test_model_can_remember_a_tool_verified_fact_with_matching_output(executor, tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    tool_output = "Exit code: 0\nstdout:\nAtlas uses Electron."
    client = FakeClient([reply("Verified.", calls=[
        tool_call("inspect", "terminal", '{"command":["pwd"]}'),
        tool_call("review", "review_knowledge", json.dumps({"facts": [{
            "category": "project",
            "fact": "The Atlas desktop app uses Electron.",
            "source": "tool_verified",
            "evidence": "Atlas uses Electron.",
        }]})),
    ], done=True)])
    agent, _ = make_agent(client, executor, knowledge=knowledge)
    agent.toolbox.call = lambda _name, _args: ToolResult(tool_output)

    assert agent.run("Check the Atlas project.") == "Verified."
    assert "The Atlas desktop app uses Electron." in knowledge.read("projects.md")


def test_knowledge_review_gate_retries_are_bounded(executor, tmp_path):
    knowledge = KnowledgeBase(tmp_path / "knowledge")
    client = FakeClient([reply("Done."), reply("Still done."), reply("Still done.")])
    agent, _ = make_agent(client, executor, knowledge=knowledge)

    answer = agent.run("Finish this task.")

    assert "couldn't complete the knowledge review" in answer
    assert len(client.requests) == 3


def test_allow_always_persists_exact_scope_and_model_sees_updated_permissions(executor, tmp_path):
    args = {"text": "Save these exact words", "sensitive": True, "reason": "submit"}
    call_args = json.dumps(args)
    client = FakeClient([
        reply(calls=[tool_call("first", "type_text", call_args)]),
        reply("Done.", calls=[tool_call("same", "type_text", call_args)], done=True),
    ])
    permissions = PermissionAllowList(tmp_path / "allowed-actions.json")
    asked = []
    agent, _ = make_agent(
        client,
        executor,
        confirm_choice=lambda description, can_always: asked.append((description, can_always)) or "always",
        permissions=permissions,
    )

    assert agent.run("type and submit this", context={"window": "Notes - OpenSky"}) == "Done."
    assert len(asked) == 1 and asked[0][1] is True
    assert [call[0] for call in executor.calls] == ["type", "type"]
    assert "type_text" in client.requests[1]["messages"][-1]["content"]
    assert permissions.path.exists()


def test_allow_always_does_not_grant_a_different_action(executor, tmp_path):
    permissions = PermissionAllowList(tmp_path / "allowed-actions.json")
    allowed = permissions.scope("click", {"x": 10, "y": 20}, 'button "Save"', "Editor")
    permissions.add(allowed)

    assert permissions.allows(allowed)
    assert not permissions.allows(permissions.scope("click", {"x": 10, "y": 20}, 'button "Delete"', "Editor"))
    assert not permissions.allows(permissions.scope("click", {"x": 11, "y": 20}, 'button "Save"', "Editor"))
    assert not permissions.allows(permissions.scope("terminal", {"command": ["rm", "file"]}, None, "Editor"))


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


def test_task_plan_is_available_and_open_steps_gate_model_completion(executor):
    plan = [{"text": "Open the settings page", "status": "pending"}]
    completed = [{"text": "Open the settings page", "status": "completed", "evidence": "The settings page is visible in the screenshot."}]
    client = FakeClient([
        reply(calls=[tool_call("p1", "update_plan", json.dumps({"steps": plan}))]),
        reply("Everything is done.", calls=[tool_call("say1", "say", '{"text":"Done."}')], done=True),  # gate must reject this
        reply("The settings page is open.", calls=[tool_call("p2", "update_plan", json.dumps({"steps": completed}))], done=True),
    ])
    agent, _ = make_agent(client, executor)

    assert agent.run("open settings") == "The settings page is open."
    assert any(tool["function"]["name"] == "update_plan" for tool in client.requests[0]["tools"])
    continuation = client.requests[2]["messages"][-1]["content"]
    assert "OpenSky checked the current task list" in continuation
    assert '"status": "pending"' in continuation
    assert agent.plan == completed
    assert len(client.requests) == 3


def test_blocked_plan_step_allows_a_clear_stop(executor):
    blocked = [{"text": "Sign in to the account", "status": "blocked", "blocker": "Please sign in, then tell me to continue."}]
    client = FakeClient([
        reply("Please sign in, then tell me to continue.",
              calls=[tool_call("p1", "update_plan", json.dumps({"steps": blocked}))], done=True),
    ])
    agent, _ = make_agent(client, executor)

    assert agent.run("open my account") == "Please sign in, then tell me to continue."
    assert agent.plan == blocked
    assert len(client.requests) == 1


def test_user_change_is_sent_with_plan_and_model_can_replace_it(executor):
    original = [{"text": "Open the first document", "status": "in_progress"}]
    revised = [{"text": "Open the second document instead", "status": "pending"}]
    completed = [{"text": "Open the second document instead", "status": "completed", "evidence": "The second document is visible."}]
    client = FakeClient([
        reply(calls=[tool_call("p1", "update_plan", json.dumps({"steps": original})),
                     tool_call("c1", "click", '{"x":1,"y":1}')]),
        reply(calls=[tool_call("p2", "update_plan", json.dumps({"steps": revised}))]),
        reply("Opened the second document.", calls=[tool_call("p3", "update_plan", json.dumps({"steps": completed}))], done=True),
    ])
    agent, _ = make_agent(client, executor)
    real_click = executor.click

    def click_and_steer(*args):
        real_click(*args)
        agent.steer("Actually, open the second document instead.")

    executor.click = click_and_steer

    assert agent.run("open the first document") == "Opened the second document."
    second_turn = client.requests[1]["messages"]
    assert "Actually, open the second document instead." in _texts(second_turn[-1])
    assert agent.plan == completed


def test_plan_completion_requires_verification_evidence(executor):
    client = FakeClient([
        reply("I verified it.", calls=[tool_call(
            "p1", "update_plan", '{"steps":[{"text":"Open settings","status":"completed"}]}'
        )]),
        reply("I need evidence before marking that step complete."),
    ])
    agent, _ = make_agent(client, executor)

    assert agent.run("open settings") == "I need evidence before marking that step complete."
    result = next(m["content"] for m in agent.messages if m.get("role") == "tool")
    assert "without verification evidence" in result
    assert agent.plan == []


def test_premature_completion_retries_are_bounded(executor):
    pending = [{"text": "Open the settings page", "status": "pending"}]
    client = FakeClient([
        reply(calls=[tool_call("p1", "update_plan", json.dumps({"steps": pending}))]),
        reply("Done."), reply("Done."), reply("Done."), reply("Done."),
    ])
    agent, _ = make_agent(client, executor)

    answer = agent.run("open settings")
    assert "couldn't verify completion" in answer
    assert len(client.requests) == 5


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


STEP_RE = re.compile(
    r"step (\d+): model (\d+\.\d+) s, actions (\d+\.\d+) s, settle (\d+\.\d+) s, screenshot (\d+\.\d+) s"
)


def _timed_records(caplog):
    return [r for r in caplog.records if r.name == "opensky.agent" and r.getMessage().startswith("step ")]


def test_each_model_step_logs_its_timing(executor, caplog):
    """Every model step logs model/actions/settle/screenshot times from the injected clock."""
    client = FakeClient([
        reply(calls=[tool_call("c1", "click", json.dumps({"x": 1, "y": 2}))]),
        reply("Done."),
    ])
    now = [0.0]
    def clock():
        now[0] += 1.0
        return now[0]
    agent, _ = make_agent(client, executor, clock=clock)
    with caplog.at_level(logging.INFO, logger="opensky.agent"):
        assert agent.run("click it") == "Done."
    assert len(client.requests) == 2  # one acting step, one answer step
    records = _timed_records(caplog)
    assert [int(STEP_RE.match(r.getMessage()).group(1)) for r in records] == [1, 2]
    for record in records:
        m = STEP_RE.match(record.getMessage())
        assert m is not None, record.getMessage()
        model, actions, settle, screenshot = (float(g) for g in m.groups()[1:])
        assert model >= 0 and actions >= 0 and settle >= 0 and screenshot >= 0
    # the ticking clock makes the model wait measurable
    assert float(STEP_RE.match(records[0].getMessage()).group(2)) > 0


def test_timing_comes_from_the_injected_clock(executor, caplog):
    """With a frozen clock every step logs 0.00 s, proving the times are not real time."""
    client = FakeClient([
        reply(calls=[tool_call("c1", "click", json.dumps({"x": 1, "y": 2}))]),
        reply("Done."),
    ])
    agent, _ = make_agent(client, executor, clock=lambda: 0.0)
    with caplog.at_level(logging.INFO, logger="opensky.agent"):
        agent.run("click it")
    msgs = [r.getMessage() for r in _timed_records(caplog)]
    assert msgs == [
        "step 1: model 0.00 s, actions 0.00 s, settle 0.00 s, screenshot 0.00 s",
        "step 2: model 0.00 s, actions 0.00 s, settle 0.00 s, screenshot 0.00 s",
    ]


def test_model_duration_excludes_action_time(executor, caplog):
    """The model duration must not include the time spent running tool calls."""
    now = [0.0]

    def clock():
        return now[0]

    class TimingClient:
        """Advances the clock while the model thinks, distinct from action time."""

        def __init__(self):
            self.requests = []
            self.calls_made = 0
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        def _create(self, **kwargs):
            self.requests.append(kwargs)
            now[0] += 5.0  # the model spends 5 s thinking
            if self.calls_made == 0:
                self.calls_made += 1
                call = SimpleNamespace(
                    id="c1", type="function",
                    function=SimpleNamespace(name="click", arguments=json.dumps({"x": 1, "y": 2})),
                )
                msg = SimpleNamespace(content="clicking", tool_calls=[call], done=False)
            else:
                msg = SimpleNamespace(content="Done.", tool_calls=None, done=False)
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    def slow_click(*a, **k):
        now[0] += 2.0  # each action spends 2 s

    client = TimingClient()
    executor.click = slow_click
    agent, _ = make_agent(client, executor, clock=clock)
    with caplog.at_level(logging.INFO, logger="opensky.agent"):
        agent.run("click it")
    msgs = [r.getMessage() for r in _timed_records(caplog)]
    step1 = STEP_RE.match(msgs[0])
    assert step1 is not None, msgs
    model, actions, settle, screenshot = (float(g) for g in step1.groups()[1:])
    assert model == 5.00, msgs
    assert actions == 2.00, msgs
    assert model != model + actions  # the durations do not overlap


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


def test_custom_instructions_join_the_system_prompt(executor):
    client = FakeClient([reply("Namaste.")])
    time = FakeTime()
    box = ToolBox(executor, capture=make_shot, sleep=time.sleep, clock=time.clock)
    agent = Agent(client, "test-model", box, instructions="Answer in Hindi.")
    agent.run("hi")
    assert "Answer in Hindi." in client.requests[0]["messages"][0]["content"]


def test_the_model_is_told_the_scale_it_should_use(executor):
    for relative, scale in ((False, "are pixels in"), (True, "from 0 to 1000")):
        client = FakeClient([reply("Hi.")])
        agent, _ = make_agent(client, executor)
        agent.toolbox.relative = relative
        agent.reset()
        agent.run("hello")
        assert scale in client.requests[0]["messages"][0]["content"]


def _chunk(content=None, index=None, id=None, name=None, arguments=None):
    calls = None
    if name is not None or arguments is not None:
        calls = [SimpleNamespace(index=index, id=id, function=SimpleNamespace(name=name, arguments=arguments))]
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=content, tool_calls=calls))])


class StreamingClient:
    """Streams scripted replies chunk by chunk, noting what the executor had done before each chunk."""

    def __init__(self, executor, *replies):
        self.executor = executor
        self.replies = list(replies)
        self.done_before = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, stream=False, **_):
        assert stream
        chunks = self.replies.pop(0)

        def play():
            for chunk in chunks:
                self.done_before.append(len(self.executor.calls))
                yield chunk
        return play()


def test_each_streamed_call_runs_before_the_reply_has_finished(executor):
    first = [_chunk(index=0, id="a", name="click", arguments='{"x": 1,'), _chunk(index=0, arguments=' "y": 2}'),
             _chunk(index=1, id="b", name="type_text", arguments='{"text": "hi"}'), _chunk(content="")]
    client = StreamingClient(executor, first, [_chunk(content="Typed it.")])
    agent, _ = make_agent(client, executor)
    assert agent.run("type hi") == "Typed it."
    assert executor.calls == [("click", 2, 4, "left", 1), ("type", "hi")]
    assert client.done_before[3] == 1  # the click was done while the model was still writing
    calls = [m for m in agent.messages if m.get("tool_calls")][0]["tool_calls"]
    assert [(c["id"], c["function"]["arguments"]) for c in calls] == [("a", '{"x": 1, "y": 2}'), ("b", '{"text": "hi"}')]


def test_streamed_calls_without_an_index_are_kept_apart(executor):
    first = [_chunk(id="a", name="press_keys", arguments='{"keys": ["ctrl", "t"]}'),
             _chunk(id="b", name="type_text", arguments='{"text": "news"}')]
    agent, _ = make_agent(StreamingClient(executor, first, [_chunk(content="Done.")]), executor)
    agent.run("new tab, type news")
    assert executor.calls == [("press", ("ctrl", "t")), ("type", "news")]


def test_stopping_mid_stream_leaves_every_call_answered(executor):
    first = [_chunk(index=0, id="a", name="click", arguments='{"x": 1, "y": 1}'),
             _chunk(index=1, id="b", name="click", arguments='{"x": 2, "y": 2}'), _chunk(index=2, id="c", name="click",
                                                                                     arguments='{"x": 3, "y": 3}')]
    client = StreamingClient(executor, first)
    agent, _ = make_agent(client, executor)
    real_click = executor.click
    executor.click = lambda *a, **k: (real_click(*a, **k), agent.stop())
    assert agent.run("click three times") == "Stopped."
    assert len(executor.calls) == 1
    asked = {c["id"] for m in agent.messages for c in m.get("tool_calls") or []}
    answered = {m["tool_call_id"] for m in agent.messages if m.get("role") == "tool"}
    assert asked and asked == answered


def test_the_list_of_controls_goes_with_each_screenshot_and_leaves_with_it(executor):
    from opensky.elements import Element

    class Reader:
        def read(self, screen):
            return [Element("button", "Send", True, (10, 10, 30, 30))]

    client = FakeClient([reply(calls=[tool_call(str(i), "scroll", '{"amount": -5}')]) for i in range(3)] + [reply("Done")])
    agent, _ = make_agent(client, executor)
    agent.toolbox.reader = Reader()
    agent.run("read it all")
    last = client.requests[-1]["messages"]
    lists = [p["text"] for m in last if isinstance(m.get("content"), list) for p in m["content"]
             if p.get("text", "").startswith("Controls on screen")]
    assert len(lists) == 2 and '#1 button "Send" @10,10' in lists[-1]  # only with the screenshots still kept


def test_pressing_a_send_button_waits_for_review_even_unflagged(executor):
    from opensky.elements import Element

    class Reader:
        def read(self, screen):
            return [Element("button", "Send", True, (10, 10, 30, 30)), Element("tab", "Inbox", True, (40, 10, 60, 30))]

        def check(self, el):
            pass

        def press(self, el):
            executor.calls.append(("press", el.name))
            return "invoke"

    client = FakeClient([reply(calls=[tool_call("a", "press", '{"element": 2}'), tool_call("b", "press", '{"element": 1}')]),
                         reply("ok")])
    asked = []
    agent, _ = make_agent(client, executor, confirm=lambda d: asked.append(d) or False)
    agent.toolbox.reader = Reader()
    agent.run("open the inbox and send it")
    assert asked == ['press(element=1) on button "Send"']  # the tab needed no review
    assert executor.calls == [("press", "Inbox")]
