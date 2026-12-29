"""A ChatGPT plan through a warm `codex app-server`, the fast path for the chatgpt bridge.

`codex exec` starts a whole coding agent for every step (about 12 s each, measured).
The app server starts once; each step is one turn on a thread that already holds the
conversation, so a step costs about 2-5 s and only the newest messages are sent.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from uuid import uuid4
from opensky.config import config_dir
import json
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Callable, Iterator, Protocol

from opensky import __version__
from opensky.bridges import REPLY_RULES, REPLY_SCHEMA, ReplyStream, parse_reply, render_lines, render_tools, tool_call

TURN_TIMEOUT = 120
STARTUP_TIMEOUT = 60
INTERRUPT_TIMEOUT = 10
# Everything a screen planner never uses. Left on, Codex starts the user's MCP servers and sends tool and skill
# descriptions with every conversation: 18,800 prompt tokens before OpenSky's own, against 9,800 (measured).
LEAN_FEATURES = (
    "apps", "plugins", "remote_plugin", "plugin_sharing", "skill_search", "skill_mcp_dependency_install", "hooks",
    "shell_tool", "unified_exec", "shell_snapshot", "multi_agent", "computer_use", "browser_use", "browser_use_external",
    "in_app_browser", "image_generation", "view_image", "goals", "sleep_tool", "tool_suggest", "memories",
)
PLANNER = (
    "You are the planner inside OpenSky, a desktop assistant. Each message brings the user's request or "
    "the results of the last actions, plus a screenshot. Decide the next UI actions and return them as data; "
    "OpenSky carries them out and shows you the screen again."
)


def _codex(exe: str, *args: str) -> str:
    try:
        done = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout if done.returncode == 0 else ""


def lean_flags(exe: str, run: Callable[..., str] = _codex) -> list[str]:
    """Switches for `codex app-server`: the lean features off, where this Codex has them, and every MCP server
    in the user's config off."""
    known = {line.split()[0] for line in run(exe, "features", "list").splitlines()
             if line.split() and "removed" not in line}
    flags = [arg for feature in LEAN_FEATURES if feature in known for arg in ("--disable", feature)]
    if "skip_host_skill_discovery" in known:
        flags += ["--enable", "skip_host_skill_discovery"]
    flags += ["-c", "skills.include_instructions=false"]
    try:  # listed with those features off, so servers that plugins bring are gone already
        servers = json.loads(run(exe, *flags, "mcp", "list", "--json") or "[]")
    except json.JSONDecodeError:
        servers = []
    for server in servers:
        name = str(server.get("name", ""))
        if server.get("enabled") and re.fullmatch(r"[A-Za-z0-9_-]+", name):
            flags += ["-c", f"mcp_servers.{name}.enabled=false"]
    return flags


class Rpc(Protocol):
    def call(self, method: str, params: dict) -> dict: ...
    def stream(self, params: dict) -> Iterator[str]: ...
    def close(self) -> None: ...


class AppServer:
    """JSON-RPC over the stdin and stdout of `codex app-server`."""

    def __init__(self) -> None:
        exe = shutil.which("codex")
        if exe is None:
            raise RuntimeError("codex is not installed")
        log_dir = config_dir() / "logs" / "codex"
        log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.log_path = log_dir / f"{uuid4().hex}.jsonl"
        self.log_lock = threading.Lock()
        self.log_error = None
        self.proc = subprocess.Popen(
            [exe, "app-server", *lean_flags(exe)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.inbox: queue.Queue[dict | None] = queue.Queue()
        self.next_id = 0
        self.lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()
        self.call("initialize", {"clientInfo": {"name": "opensky", "version": __version__}}, STARTUP_TIMEOUT)
        self._send({"method": "initialized"})

    def _record(self, direction: str, message: dict) -> None:
        entry = {"time": datetime.now(timezone.utc).isoformat(), "direction": direction, "message": message}
        with self.log_lock:
            fd = os.open(self.log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as log:
                log.write(json.dumps(entry, ensure_ascii=False) + "\n")
    def _read(self) -> None:
        for line in self.proc.stdout:
            try:
                message = json.loads(line)
                self._record("from_codex", message)
                self.inbox.put(message)
            except json.JSONDecodeError:
                continue
            except OSError as exc:
                self.log_error = str(exc)
                break
        self.inbox.put(None)  # the server exited

    def _send(self, message: dict) -> None:
        self._record("to_codex", message)
        try:
            self.proc.stdin.write(json.dumps(message) + "\n")
            self.proc.stdin.flush()
        except OSError:
            raise RuntimeError("codex app-server stopped") from None

    def _next(self, timeout: float) -> dict:
        try:
            message = self.inbox.get(timeout=timeout)
        except queue.Empty:
            raise RuntimeError(f"ChatGPT gave no answer in {timeout:.0f} s") from None
        if message is None:
            if self.log_error:
                raise RuntimeError(f"Could not write Codex log: {self.log_error}")
            raise RuntimeError("codex app-server stopped; run `codex login` if you are signed out")
        return message

    def call(self, method: str, params: dict, timeout: float = TURN_TIMEOUT) -> dict:
        with self.lock:
            self.next_id += 1
            request_id = self.next_id
            self._send({"id": request_id, "method": method, "params": params})
            while True:
                message = self._next(timeout)
                if message.get("id") == request_id and "method" not in message:
                    if "error" in message:
                        raise RuntimeError(f"codex {method}: {message['error'].get('message', message['error'])}")
                    return message.get("result") or {}

    def stream(self, params: dict) -> Iterator[str]:
        """Run a turn, yielding the reply as the model writes it. Closed early, the turn is interrupted."""
        turn_id = (self.call("turn/start", params).get("turn") or {}).get("id")
        written, finished = "", False
        try:
            while True:
                message = self._next(TURN_TIMEOUT)
                method, data = message.get("method"), message.get("params") or {}
                if "id" in message and method:  # the server asks for approval; a planner never needs it
                    self._send({"id": message["id"], "result": {"decision": "decline"}})
                elif method == "item/agentMessage/delta":
                    piece = str(data.get("delta") or "")
                    written += piece
                    yield piece
                elif method == "item/completed" and data.get("item", {}).get("type") == "agentMessage":
                    text = data["item"].get("text", "")
                    if text.startswith(written) and len(text) > len(written):  # pieces that never came as deltas
                        rest, written = text[len(written):], text
                        yield rest
                elif method == "turn/completed":
                    finished = True
                    turn = data.get("turn") or {}
                    if turn.get("status") == "failed":
                        raise RuntimeError(f"ChatGPT: {(turn.get('error') or {}).get('message', 'the turn failed')}")
                    return
        finally:
            if not finished and turn_id:
                self._interrupt(params["threadId"], turn_id)

    def _interrupt(self, thread_id: str, turn_id: str) -> None:
        """Stop a turn and wait for it to end, so the next one starts on a quiet thread."""
        try:
            self.call("turn/interrupt", {"threadId": thread_id, "turnId": turn_id}, INTERRUPT_TIMEOUT)
            while self._next(INTERRUPT_TIMEOUT).get("method") != "turn/completed":
                pass
        except RuntimeError:
            self.close()  # it would not stop: the client starts a fresh server for the next step

    def close(self) -> None:
        if self.proc.poll() is not None:
            return
        if sys.platform == "win32":  # `codex` is a .cmd shim: kill() alone would leave node and codex.exe running
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            self.proc.kill()


@dataclass
class CodexClient:
    """Duck-types `openai.OpenAI` like CliClient, keeping one Codex thread per conversation."""

    backend: object = None
    connect: Callable[[], Rpc] = AppServer
    chat: SimpleNamespace = field(init=False)
    rpc: Rpc | None = field(default=None, init=False)
    thread: str | None = field(default=None, init=False)
    model: str | None = field(default=None, init=False)
    sent: int = field(default=0, init=False)  # messages the thread already holds
    lock: threading.Lock = field(default_factory=threading.Lock, init=False)

    def __post_init__(self) -> None:
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def warm(self, model: str | None = None, messages: list[dict] | None = None, tools: list[dict] | None = None) -> None:
        """Start the server ahead of the first task (it takes a few seconds), and the conversation too
        when the agent's instructions are known (another 1.4 s, measured)."""
        with self.lock:
            rpc = self._server()
            if messages is not None and (self.thread is None or len(messages) < self.sent):  # none yet, or a new chat
                self._start_thread(rpc, model or None, messages, tools or [])

    def _server(self) -> Rpc:
        if self.rpc is None:
            self.rpc = self.connect()
        return self.rpc

    def create(self, model: str | None, messages: list[dict], tools: list[dict] | None = None, stream: bool = False,
               **_) -> Iterator[SimpleNamespace] | SimpleNamespace:
        chunks = self._chunks(model or None, messages, tools or [])
        if stream:
            return chunks
        content, calls, done = "", [], False
        for chunk in chunks:
            delta = chunk.choices[0].delta
            content += delta.content or ""
            calls += [SimpleNamespace(id=c.id, type="function", function=c.function) for c in delta.tool_calls or []]
            done = done or chunk.done
        message = SimpleNamespace(content=content, tool_calls=calls, done=done)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    def _chunks(self, model: str | None, messages: list[dict], tools: list[dict]) -> Iterator[SimpleNamespace]:
        """The reply as OpenAI-style stream chunks, each call sent as soon as its JSON object closes."""
        with self.lock:
            try:
                rpc = self._server()
                if self.thread is None or len(messages) < self.sent or model != self.model:  # new chat or new model
                    self._start_thread(rpc, model, messages, tools)
                new = [m for m in messages[self.sent:] if m.get("role") != "system"]
                text = "\n".join(render_lines(new)) or "Continue."
                parts: list[dict] = [{"type": "text", "text": text}]
                image = _newest_image_url(new)
                if image:
                    parts.append({"type": "image", "url": image})
                self.sent = len(messages) + 1  # the thread also holds the reply the agent appends next
                reply = ReplyStream()
                said, sent = False, 0
                pieces = rpc.stream({"threadId": self.thread, "input": parts, "outputSchema": REPLY_SCHEMA,
                                     "effort": "low"})
                try:
                    for piece in pieces:
                        calls = reply.feed(piece)
                        if reply.say and not said:
                            said = True
                            say_async(reply.say)
                            yield _chunk(content=reply.say)
                        for call in calls:
                            yield _chunk(call=tool_call(call), index=sent)
                            sent += 1
                finally:
                    pieces.close()
                final = parse_reply(reply.text)  # also reads a reply the stream could not, such as one in prose
                if final.content and not said:
                    yield _chunk(content=final.content)
                for index, call in enumerate(final.tool_calls[sent:], start=sent):
                    yield _chunk(call=call, index=index)
                yield _chunk(done=getattr(final, "done", False))
            except RuntimeError:
                self.close()  # start clean on the next step
                raise

    def _start_thread(self, rpc: Rpc, model: str | None, messages: list[dict], tools: list[dict]) -> None:
        system = next((m.get("content") or "" for m in messages if m.get("role") == "system"), "")
        instructions = "\n\n".join([PLANNER, system, render_tools(tools), REPLY_RULES])
        params = {
            "ephemeral": True, "sandbox": "danger-full-access", "approvalPolicy": "never", "model_reasoning_effort":"medium",
            "cwd": tempfile.gettempdir(), "baseInstructions": instructions,
        }
        if model:
            params["model"] = model
        started = rpc.call("thread/start", params)
        self.thread, self.model, self.sent = started["thread"]["id"], model, 0

    def close(self) -> None:
        if self.rpc is not None:
            self.rpc.close()
        self.rpc, self.thread, self.sent = None, None, 0


def _chunk(content: str | None = None, call: SimpleNamespace | None = None, index: int = 0,
           done: bool = False) -> SimpleNamespace:
    calls = None
    if call is not None:  # complete already: the agent can run it without waiting for the next one to start
        calls = [SimpleNamespace(index=index, id=call.id, function=call.function, complete=True)]
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=content, tool_calls=calls))],
                           done=done)


class SpeechQueue:
    """Play spoken replies one at a time without blocking the model/rendering thread."""

    def __init__(self, run: Callable[[str], None]):
        self._run = run
        self._items: queue.Queue[str] = queue.Queue()
        self._worker = threading.Thread(target=self._work, name="opensky-speech", daemon=True)
        self._worker.start()

    def submit(self, text: str) -> None:
        self._items.put(text)

    def _work(self) -> None:
        while True:
            text = self._items.get()
            try:
                self._run(text)
            except OSError:
                log.debug("could not start the say command", exc_info=True)
            finally:
                self._items.task_done()


def _run_say(text: str) -> None:
    subprocess.run(
        ["say", text], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        check=False,
    )


_speech_queue: SpeechQueue | None = None
_speech_queue_lock = threading.Lock()


def say_async(text: str) -> None:
    """Queue speech on one shared worker so captions render immediately and voices never overlap."""
    global _speech_queue
    with _speech_queue_lock:
        if _speech_queue is None:
            _speech_queue = SpeechQueue(_run_say)
        speech_queue = _speech_queue
    speech_queue.submit(text)


def _newest_image_url(messages: list[dict]) -> str | None:
    for m in reversed(messages):
        content = m.get("content")
        if isinstance(content, list):
            for part in reversed(content):
                url = (part.get("image_url") or {}).get("url", "") if part.get("type") == "image_url" else ""
                if url.startswith("data:image/"):  # only our own screenshots, never a link to fetch
                    return url
    return None
