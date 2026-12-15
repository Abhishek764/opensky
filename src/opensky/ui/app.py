"""Wires the command bar, the overlay, global input and the agent together.

The agent runs on a worker thread. Everything it wants to show goes through
Qt signals so all drawing happens on the main thread.
"""

from __future__ import annotations

import sys
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from opensky import context as ctx
from opensky import voice
from opensky.actions import Executor
from opensky.agent import Agent
from opensky.config import Config
from opensky.llm import make_client, make_stt_client
from opensky.monitor import InputMonitor
from opensky.screen import capture
from opensky.tools import ToolBox
from opensky.ui.bar import CommandBar
from opensky.ui.overlay import Overlay

CONFIRM_TIMEOUT = 120


class Bridge(QObject):
    summon = Signal(object)  # context dict
    toggle_or_stop = Signal()
    stop = Signal(str)
    event = Signal(str, str)
    finished = Signal(str)
    confirm_request = Signal(str)
    overlay = Signal(str, object)
    transcript = Signal(str)


class SignalOverlay:
    """The overlay as the worker thread sees it: every call becomes a signal."""

    def __init__(self, bridge: Bridge) -> None:
        self.bridge = bridge

    def point(self, x, y, label):
        self.bridge.overlay.emit("point", (x, y, label))

    def annotate(self, shape, geom, text, color):
        self.bridge.overlay.emit("annotate", (shape, geom, text, color))

    def say(self, text):
        self.bridge.overlay.emit("say", (text,))

    def clear(self):
        self.bridge.overlay.emit("clear", ())

    def pulse(self, x, y):
        self.bridge.overlay.emit("pulse", (x, y))


class OpenSkyApp:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.qt = QApplication.instance() or QApplication(sys.argv)
        self.qt.setQuitOnLastWindowClosed(False)
        self.bridge = Bridge()
        self.executor = Executor(cfg.mouse_speed)
        self.overlay = Overlay()
        self.bar = CommandBar(voice_enabled=voice.available())
        self.recorder = voice.Recorder() if voice.available() else None

        _, model, _ = cfg.resolve()
        self.toolbox = ToolBox(
            self.executor,
            capture=lambda: capture(cfg.screenshot_max_width, cfg.grid),
            overlay=SignalOverlay(self.bridge),
        )
        self.agent = Agent(
            make_client(cfg),
            model,
            self.toolbox,
            max_steps=cfg.max_steps,
            keep_screenshots=cfg.keep_screenshots,
            settle_seconds=cfg.settle_seconds,
            confirm=self._confirm,
            confirm_all=cfg.confirm_all_actions,
            on_event=lambda kind, text: self.bridge.event.emit(kind, text),
        )
        self.monitor = InputMonitor(
            cfg.hotkey,
            self.executor,
            on_hotkey=self._on_hotkey,
            on_stop=lambda why: self.bridge.stop.emit(why),
            mouse_interrupt=cfg.mouse_interrupt,
        )

        self.running = False
        self.context: dict = {}
        self._confirm_event = threading.Event()
        self._confirm_ok = False

        b = self.bridge
        b.summon.connect(self._summon)
        b.toggle_or_stop.connect(self._toggle_or_stop)
        b.stop.connect(self._stop)
        b.event.connect(self._on_event)
        b.finished.connect(self._on_finished)
        b.confirm_request.connect(self.bar.ask)
        b.overlay.connect(self.overlay.handle)
        b.transcript.connect(self._on_transcript)
        self.bar.submitted.connect(self._start)
        self.bar.stop_clicked.connect(lambda: self._stop("Stopped"))
        self.bar.confirm_answer.connect(self._on_confirm_answer)
        self.bar.mic_clicked.connect(self._toggle_mic)
        self.bar.new_chat.connect(self._new_chat)

    # -- summon / stop ---------------------------------------------------------

    def _on_hotkey(self) -> None:
        # Runs on the keyboard listener thread.
        if self.running or self.bar.isVisible():
            self.bridge.toggle_or_stop.emit()
            return
        threading.Thread(target=self._gather_context, daemon=True).start()

    def _gather_context(self) -> None:
        context = {"window": ctx.active_window_title(), "handle": ctx.foreground_handle()}
        if self.cfg.grab_selection:
            context["selection"] = ctx.grab_selection()
        self.bridge.summon.emit(context)

    def _summon(self, context: dict) -> None:
        self.context = context
        label = []
        if context.get("window"):
            label.append(f"In: {context['window'][:60]}")
        if context.get("selection"):
            label.append(f"Selection: {len(context['selection'])} chars")
        self.bar.summon(" · ".join(label) or None)

    def _toggle_or_stop(self) -> None:
        if self.running:
            self._stop("Stopped")
        else:
            self.bar.hide()

    def _stop(self, why: str) -> None:
        if not self.running:
            return
        self.agent.stop()
        self._confirm_ok = False
        self._confirm_event.set()
        self.bar.set_status(why)
        self.overlay.say(why)

    def _new_chat(self) -> None:
        if not self.running:
            self.agent.reset()
            self.overlay.clear()
            self.bar.show_answer("")
            self.bar.set_status("New conversation")

    # -- running ---------------------------------------------------------------

    def _start(self, text: str) -> None:
        if self.running:
            return
        self.running = True
        self.bar.set_running(True)
        self.overlay.clear()
        self.overlay.set_working(True)
        context = {k: v for k, v in self.context.items() if k in ("window", "selection")}
        self.context.pop("selection", None)  # only send the selection once
        handle = self.context.get("handle")

        def work() -> None:
            ctx.focus_handle(handle)  # give the keyboard back to the user's app
            self.monitor.arm()
            try:
                answer = self.agent.run(text, context)
            except Exception as e:
                answer = f"Something went wrong: {type(e).__name__}: {e}"
            finally:
                self.monitor.disarm()
            self.bridge.finished.emit(answer)

        threading.Thread(target=work, daemon=True).start()

    def _on_event(self, kind: str, text: str) -> None:
        if kind == "tool":
            self.bar.set_status(f"→ {text[:110]}")
        elif kind in ("status", "error"):
            self.bar.set_status(text)
        elif kind == "assistant":
            self.overlay.say(text)

    def _on_finished(self, answer: str) -> None:
        self.running = False
        self.overlay.set_working(False)
        self.bar.set_running(False)
        self.bar.set_status("Ready")
        self.bar.show_answer(answer)
        self.bar.show()

    # -- review ----------------------------------------------------------------

    def _confirm(self, description: str) -> bool:
        # Runs on the agent thread; blocks until the user answers.
        self.monitor.disarm()
        handle = ctx.foreground_handle()
        self._confirm_event.clear()
        self._confirm_ok = False
        self.bridge.confirm_request.emit(description)
        self._confirm_event.wait(CONFIRM_TIMEOUT)
        ok = self._confirm_ok and not self.agent.stop_event.is_set()
        if ok:
            ctx.focus_handle(handle)
            self.monitor.arm()
        return ok

    def _on_confirm_answer(self, ok: bool) -> None:
        self._confirm_ok = ok
        self._confirm_event.set()

    # -- voice -----------------------------------------------------------------

    def _toggle_mic(self) -> None:
        if self.recorder is None:
            return
        if not self.recorder.recording:
            self.recorder.start()
            self.bar.set_recording(True)
            self.bar.set_status("Listening… click the mic again when you're done")
            return
        wav = self.recorder.stop()
        self.bar.set_recording(False)
        self.bar.set_status("Transcribing…")

        def work() -> None:
            try:
                text = voice.transcribe(make_stt_client(self.cfg), self.cfg.stt_model, wav)
            except Exception as e:
                self.bridge.event.emit("error", f"Speech to text failed: {e}")
                return
            self.bridge.transcript.emit(text)

        threading.Thread(target=work, daemon=True).start()

    def _on_transcript(self, text: str) -> None:
        if text:
            self.bar.set_status(f"Heard: {text[:100]}")
            self._start(text)
        else:
            self.bar.set_status("Didn't catch that")

    # -- main --------------------------------------------------------------------

    def exec(self) -> int:
        self.monitor.start()
        self.overlay.show()
        self.bar.summon(None)
        return self.qt.exec()


def run_app(cfg: Config) -> int:
    # Qt makes the process per-monitor DPI aware itself; capture, input and
    # drawing then all agree on physical pixels.
    return OpenSkyApp(cfg).exec()
