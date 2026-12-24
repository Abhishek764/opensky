"""Bounded argv-based terminal execution for the agent tool system."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

TIMEOUT_SECONDS = 20
MAX_OUTPUT_CHARS = 32_000
MAX_ARGUMENT_CHARS = 20_000
READ_ONLY_COMMANDS = {"cat", "file", "grep", "head", "ls", "pwd", "rg", "stat", "tail", "wc", "where", "which"}
READ_ONLY_GIT = {"branch", "diff", "log", "show", "status"}
_EXECUTING_FIND_FLAGS = {"-exec", "-execdir", "-ok", "-okdir", "-delete"}


def _command_parts(args: dict) -> list[str] | None:
    command = args.get("command")
    if (not isinstance(command, list) or not command or len(command) > 64
            or any(not isinstance(part, str) or not part or "\0" in part or len(part) > MAX_ARGUMENT_CHARS for part in command)):
        return None
    return command


def _outside_path_token(token: str, root: Path) -> bool:
    # Only paths that resolve outside the task directory require review.
    for candidate in (token, token.split("=", 1)[-1]):
        if candidate.startswith(("~/", "~\\")):
            return True
        path = Path(candidate)
        try:
            resolved = path.resolve() if path.is_absolute() else (root / path).resolve()
            if not resolved.is_relative_to(root):
                return True
        except (OSError, RuntimeError):
            return True
    return False


def _path_operands(parts: list[str], root: Path, allowed_flags: set[str]) -> list[str] | None:
    operands: list[str] = []
    options = True
    for part in parts:
        if options and part == "--":
            options = False
        elif options and part.startswith("-"):
            if part not in allowed_flags:
                return None
        else:
            if _outside_path_token(part, root):
                return None
            operands.append(part)
    return operands


def _reversible_mutation(command: list[str], root: Path) -> bool:
    """A small allowlist of workspace changes that cannot overwrite or discard existing content."""
    name, parts = command[0].lower(), command[1:]
    if name == "mkdir":
        operands = _path_operands(parts, root, {"-p", "--parents", "-v", "--verbose"})
        return bool(operands)
    if name == "touch":
        operands = _path_operands(parts, root, set())
        return bool(operands)
    if name in {"cp", "mv"}:
        operands = _path_operands(parts, root, {"-n", "--no-clobber"})
        return len(operands or []) == 2 and bool(operands) and any(
            part in {"-n", "--no-clobber"} for part in parts
        )
    if name == "git":
        if parts and parts[0] == "add":
            operands = _path_operands(parts[1:], root, set())
            return bool(operands)
        if len(parts) >= 3 and parts[0] == "restore" and parts[1] == "--staged":
            operands = _path_operands(parts[2:], root, set())
            return bool(operands)
    return False


def requires_review(args: dict, root: Path | None = None) -> bool:
    """Require review unless the command is read-only or a narrowly reversible workspace change."""
    if args.get("sensitive"):
        return True
    command = _command_parts(args)
    if command is None:
        return True
    if command[0] == "opensky-knowledge":
        from opensky.knowledge import KnowledgeBase

        return not KnowledgeBase.terminal_command_is_safe(command[1:])
    root = (root or Path.cwd()).resolve()
    cwd_value = args.get("cwd") or root
    if not isinstance(cwd_value, (str, os.PathLike)):
        return True
    cwd = Path(cwd_value)
    if not cwd.is_absolute():
        cwd = root / cwd
    try:
        if not cwd.resolve().is_relative_to(root):
            return True
    except (OSError, RuntimeError):
        return True

    executable = command[0]
    if Path(executable).name != executable:
        return True
    name = executable.lower()
    if name == "git":
        subcommand = next((part for part in command[1:] if not part.startswith("-")), "")
        if subcommand in READ_ONLY_GIT:
            if any(part in {"-c", "--config-env", "--ext-diff", "--textconv"} or part.startswith("--output")
                   for part in command[1:]):
                return True
        elif _reversible_mutation(command, root):
            return False
        else:
            return True
    elif name not in READ_ONLY_COMMANDS:
        return not _reversible_mutation(command, root)

    if name == "find" or any(part.lower() in _EXECUTING_FIND_FLAGS for part in command[1:]):
        return True
    if name == "rg" and any(part == "--pre" or part.startswith("--pre=") or part == "--pre-glob"
                             for part in command[1:]):
        return True
    if any(_outside_path_token(part, root) for part in command[1:]):
        return True
    return False


class Terminal:
    def __init__(self, root: Path | None = None, timeout: int = TIMEOUT_SECONDS, knowledge=None) -> None:
        self.root = (root or Path.cwd()).resolve()
        self.timeout = timeout
        self.knowledge = knowledge

    def run(self, args: dict) -> str:
        command = _command_parts(args)
        if command is None:
            raise ValueError("command must be a non-empty array of at most 64 strings")
        if command[0] == "opensky-knowledge":
            from opensky.knowledge import KnowledgeBase

            base = self.knowledge or KnowledgeBase()
            return base.terminal_command(command[1:])
        cwd_value = args.get("cwd") or self.root
        if not isinstance(cwd_value, (str, os.PathLike)):
            raise ValueError("working directory must be a path string")
        cwd = Path(cwd_value)
        if not cwd.is_absolute():
            cwd = self.root / cwd
        cwd = cwd.resolve(strict=True)
        if not cwd.is_dir():
            raise ValueError("working directory must be a directory")
        if not cwd.is_relative_to(self.root):
            raise ValueError("working directory must stay inside OpenSky's task directory")

        env = os.environ.copy()
        env.update({"GIT_PAGER": "cat", "PAGER": "cat", "GIT_TERMINAL_PROMPT": "0"})
        if command[0].lower() == "git":
            command = [command[0], "--no-pager", *command[1:]]
        try:
            result = subprocess.run(command, cwd=cwd, shell=False, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=self.timeout, env=env,
                                    check=False)
        except subprocess.TimeoutExpired as error:
            stdout = _clip(error.stdout or "")
            stderr = _clip(error.stderr or "")
            raise TimeoutError(f"command exceeded {self.timeout} seconds\n{stdout}{stderr}") from None
        output = f"Exit code: {result.returncode}"
        if result.stdout:
            output += "\nstdout:\n" + _clip(result.stdout)
        if result.stderr:
            output += "\nstderr:\n" + _clip(result.stderr)
        return output


def _clip(value: str | bytes) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    if len(value) > MAX_OUTPUT_CHARS:
        return value[:MAX_OUTPUT_CHARS] + "\n[output truncated]"
    return value
