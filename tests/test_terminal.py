import subprocess
from types import SimpleNamespace

import pytest

from opensky.safety import needs_review
from opensky.terminal import MAX_OUTPUT_CHARS, Terminal, _clip, requires_review


def test_read_only_task_directory_commands_need_no_review(tmp_path):
    assert not requires_review({"command": ["rg", "needle", "."]}, tmp_path)
    assert not requires_review({"command": ["git", "status"]}, tmp_path)


@pytest.mark.parametrize("command", [
    ["mkdir", "new-folder"],
    ["mkdir", "-p", "nested/new-folder"],
    ["touch", "new-note.txt"],
    ["cp", "-n", "source.txt", "copy.txt"],
    ["mv", "--no-clobber", "source.txt", "renamed.txt"],
    ["git", "add", "src/opensky/agent.py"],
    ["git", "restore", "--staged", "src/opensky/agent.py"],
])
def test_recoverable_workspace_changes_need_no_review(command, tmp_path):
    assert not requires_review({"command": command}, tmp_path)


@pytest.mark.parametrize("command", [
    ["python", "-c", "print('hi')"],
    ["rm", "-rf", "build"],
    ["find", ".", "-delete"],
    ["rg", "--pre", "cat", "needle"],
    ["cat", "../private.txt"],
    ["cp", "source.txt", "destination.txt"],
    ["mv", "source.txt", "destination.txt"],
    ["git", "reset", "--hard"],
    ["git", "add", "-A"],
])
def test_commands_that_can_execute_or_escape_the_task_directory_need_review(command, tmp_path):
    assert requires_review({"command": command}, tmp_path)
    assert needs_review("terminal", {"command": command})


def test_sensitive_flag_and_outside_working_directory_require_review(tmp_path):
    assert needs_review("terminal", {"command": ["pwd"], "sensitive": True})
    assert requires_review({"command": ["pwd"], "cwd": str(tmp_path.parent)}, tmp_path)


def test_terminal_runs_argv_without_a_shell_and_returns_bounded_output(tmp_path, monkeypatch):
    seen = {}

    def run(command, **kwargs):
        seen["command"] = command
        seen.update(kwargs)
        return SimpleNamespace(returncode=0, stdout="ok\n", stderr="")

    monkeypatch.setattr("opensky.terminal.subprocess.run", run)
    result = Terminal(root=tmp_path).run({"command": ["rg", "needle", "."]})

    assert seen["command"] == ["rg", "needle", "."]
    assert seen["shell"] is False
    assert seen["cwd"] == tmp_path
    assert seen["timeout"] == 20
    assert "stdout:\nok" in result
    assert "[output truncated]" in _clip("x" * (MAX_OUTPUT_CHARS + 1))


def test_terminal_rejects_working_directory_outside_its_root(tmp_path):
    terminal = Terminal(root=tmp_path)
    with pytest.raises(ValueError, match="inside OpenSky's task directory"):
        terminal.run({"command": ["pwd"], "cwd": str(tmp_path.parent)})


def test_terminal_reports_timeout(tmp_path, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"], output="still running")

    monkeypatch.setattr("opensky.terminal.subprocess.run", timeout)
    with pytest.raises(TimeoutError, match="exceeded 20 seconds"):
        Terminal(root=tmp_path).run({"command": ["pwd"]})
