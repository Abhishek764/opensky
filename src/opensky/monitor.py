"""Global input watching: the summon hotkey, Esc-Esc to stop, and "the user grabbed the mouse".

Skydive always puts the user first: move the mouse and it backs off. We do the
same by comparing every mouse move against where the agent last put the cursor.
"""

from __future__ import annotations

import math
import time
from typing import Callable

ESC_WINDOW = 0.6  # seconds between the two Esc presses
MOUSE_SLACK = 40  # pixels the cursor may drift before we call it the user's


class InputMonitor:
    def __init__(
        self,
        hotkey: str,
        executor,
        on_hotkey: Callable[[], None],
        on_stop: Callable[[str], None],
        mouse_interrupt: bool = True,
    ):
        self.hotkey = hotkey
        self.executor = executor
        self.on_hotkey = on_hotkey
        self.on_stop = on_stop
        self.mouse_interrupt = mouse_interrupt
        self.armed = False
        self._baseline: tuple[int, int] | None = None
        self._last_esc = 0.0
        self._kb = None
        self._mouse = None

    def start(self) -> None:
        from pynput import keyboard, mouse

        hk = keyboard.HotKey(keyboard.HotKey.parse(self.hotkey), self.on_hotkey)

        def on_press(key):
            if key == keyboard.Key.esc:
                now = time.monotonic()
                if self.armed and now - self._last_esc < ESC_WINDOW:
                    self.on_stop("Esc pressed twice")
                self._last_esc = now
            hk.press(self._kb.canonical(key))

        def on_release(key):
            hk.release(self._kb.canonical(key))

        self._kb = keyboard.Listener(on_press=on_press, on_release=on_release)
        self._kb.daemon = True
        self._kb.start()

        if self.mouse_interrupt:
            self._mouse = mouse.Listener(on_move=self._on_move)
            self._mouse.daemon = True
            self._mouse.start()

    def stop(self) -> None:
        for listener in (self._kb, self._mouse):
            if listener is not None:
                listener.stop()

    def arm(self) -> None:
        """Start treating mouse moves as interruptions (the agent is running)."""
        try:
            self._baseline = self.executor.cursor()
        except Exception:
            self._baseline = None
        self.executor.last_pos = None
        self.armed = True

    def disarm(self) -> None:
        self.armed = False

    def _on_move(self, x: int, y: int) -> None:
        if not self.armed or self.executor.agent_is_busy():
            return
        ref = self.executor.last_pos or self._baseline
        if ref is None:
            self._baseline = (x, y)
            return
        if math.dist(ref, (x, y)) > MOUSE_SLACK:
            self.armed = False
            self.on_stop("You moved the mouse, so I stepped back")
