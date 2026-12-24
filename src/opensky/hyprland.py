"""Opt-in Hyprland backend. Coordinates outside this module are physical pixels."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from evdev import UInput

from PIL import Image


def enabled() -> bool:
    return sys.platform == "linux" and os.getenv("OPENSKY_HYPRLAND") == "1"


def _run(*args: str, data: bytes | None = None) -> bytes:
    try:
        return subprocess.run(args, input=data, capture_output=True, check=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"{args[0]} failed. Check the Hyprland session and installed tools.") from exc


def _query(name: str) -> Any:
    return json.loads(_run("hyprctl", name, "-j"))


# None means ordinary agent navigation. An empty target means a handoff
# was requested but the compositor could not establish a recipient.
_expected: ContextVar[str | None] = ContextVar("expected_window", default=None)


def keyboard_target() -> str:
    try:
        win = _query("activewindow")
        if not isinstance(win, dict) or win.get("class") == "opensky":
            return ""
        address, pid = win.get("address"), win.get("pid")
        if address and address != "0x0" and isinstance(pid, int) and pid > 0:
            return f"{address}:{pid}"
    except (RuntimeError, ValueError):
        pass
    return ""


@contextmanager
def keyboard_handoff(target: str | None):
    token = _expected.set(target)
    try:
        yield
    finally:
        _expected.reset(token)


def _verify_recipient() -> None:
    target = _expected.get()
    if target is not None and (not target or keyboard_target() != target):
        raise FailSafeException("Keyboard target changed or unavailable. No keys sent.")


@dataclass(frozen=True)
class Output:
    name: str
    width: int
    height: int
    scale: float

    def logical(self, x: int, y: int) -> tuple[int, int]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("Point outside the captured output")
        return (min(round(x / self.scale), round(self.width / self.scale) - 1),
                min(round(y / self.scale), round(self.height / self.scale) - 1))


def output() -> Output:
    if not os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or not os.getenv("WAYLAND_DISPLAY"):
        raise RuntimeError("OPENSKY_HYPRLAND needs a running Hyprland session")
    monitors = _query("monitors")
    if len(monitors) != 1 or any(monitors[0][key] for key in ("x", "y", "transform")):
        raise RuntimeError("OpenSky needs one unrotated Hyprland output at 0,0")
    m = monitors[0]
    return Output(m["name"], m["width"], m["height"], m["scale"])


def capture() -> Image.Image:
    screen = output()
    # PPM avoids PNG compression in the model's screenshot loop.
    raw = _run("grim", "-o", screen.name, "-t", "ppm", "-")
    with Image.open(io.BytesIO(raw)) as image:
        if image.size != (screen.width, screen.height):
            raise RuntimeError("Capture size differs from the Hyprland output")
        return image.convert("RGB")


def switch_workspace(number: int) -> None:
    if not 1 <= number <= 999:
        raise ValueError("Expected workspace 1–999")
    _run("hyprctl", "dispatch", f'hl.dsp.focus({{workspace="{number}"}})')
    if _query("activeworkspace")["id"] != number:
        raise RuntimeError(f"Could not switch to workspace {number}")


def _position() -> tuple[int, int]:
    pos = _query("cursorpos")
    return pos["x"], pos["y"]


def check_input() -> str:
    screen = output()
    if not shutil.which("wtype"):
        raise RuntimeError("Install wtype for keyboard input")
    if not os.access("/dev/uinput", os.R_OK | os.W_OK):
        raise RuntimeError("Need read and write access to /dev/uinput for mouse buttons")
    import evdev

    return f"{screen.name} at {screen.scale}x, {evdev.UInput.__name__} and wtype"


class FailSafeException(RuntimeError):
    """Agent._run_call treats this like the PyAutoGUI corner stop."""


def _check_corner(screen: Output) -> tuple[int, int]:
    x, y = _position()
    right, bottom = screen.logical(screen.width - 1, screen.height - 1)
    if x in (0, right) and y in (0, bottom):
        raise FailSafeException("Pointer in a screen corner")
    return x, y


class Desktop:
    """The subset of the Executor GUI interface used for native Wayland input."""

    def __init__(self) -> None:
        self._mouse: UInput | None = None

    def position(self) -> tuple[int, int]:
        scale = output().scale
        x, y = _position()
        return round(x * scale), round(y * scale)

    def moveTo(self, x: int, y: int, duration: float = 0) -> None:
        screen = output()
        _check_corner(screen)
        target = screen.logical(x, y)
        # Relative motion is accelerated by the compositor. Request an absolute
        # position, then check where it landed before sending any button event.
        a, b = target
        _run("hyprctl", "dispatch", f"hl.dsp.cursor.move({{x={a},y={b}}})")
        for _ in range(10):
            if _position() == target:
                return
            time.sleep(0.02)
        raise RuntimeError("Pointer missed the target. No click sent.")

    def _device(self) -> UInput:
        if self._mouse is not None:
            return self._mouse
        from evdev import UInput, ecodes as ec

        name = f"opensky-{os.getpid()}"
        caps = {ec.EV_KEY: [ec.BTN_LEFT, ec.BTN_RIGHT, ec.BTN_MIDDLE],
                ec.EV_REL: [ec.REL_X, ec.REL_Y, ec.REL_WHEEL]}
        mouse = UInput(caps, name=name)
        try:
            # Device creation precedes compositor registration. Early clicks disappear.
            for _ in range(60):
                if any(m["name"] == name for m in _query("devices")["mice"]):
                    self._mouse = mouse
                    return mouse
                time.sleep(0.05)
            raise RuntimeError("Hyprland did not register the OpenSky mouse")
        finally:
            if self._mouse is None:
                mouse.close()

    def _release(self, mouse: UInput, code: int) -> None:
        from evdev import ecodes as ec

        try:
            mouse.write(ec.EV_KEY, code, 0)
            mouse.syn()
        except OSError:
            self._mouse = None
            mouse.close()
            raise

    def click(self, x: int, y: int, clicks: int, interval: float, button: str) -> None:
        from evdev import ecodes as ec

        code = {"left": ec.BTN_LEFT, "right": ec.BTN_RIGHT, "middle": ec.BTN_MIDDLE}[button]
        mouse = self._device()
        self.moveTo(x, y)
        screen = output()
        target = screen.logical(x, y)
        for i in range(clicks):
            if i:
                time.sleep(interval)
            if _check_corner(screen) != target:
                raise RuntimeError("Pointer moved before click")
            mouse.write(ec.EV_KEY, code, 1)
            try:
                mouse.syn()
            finally:
                self._release(mouse, code)

    def drag(self, x1: int, y1: int, x: int, y: int) -> None:
        from evdev import ecodes as ec

        mouse = self._device()
        self.moveTo(x1, y1)
        screen = output()
        if _check_corner(screen) != screen.logical(x1, y1):
            raise RuntimeError("Pointer moved before drag")
        mouse.write(ec.EV_KEY, ec.BTN_LEFT, 1)
        try:
            mouse.syn()
            self.moveTo(x, y)
        finally:
            self._release(mouse, ec.BTN_LEFT)

    def scroll(self, amount: int) -> None:
        from evdev import ecodes as ec

        mouse = self._device()
        _check_corner(output())
        mouse.write(ec.EV_REL, ec.REL_WHEEL, amount)
        mouse.syn()

    def write(self, text: str, interval: float = 0) -> None:
        # stdin keeps text out of the process list and out of option parsing.
        _check_corner(output())
        _verify_recipient()
        _run("wtype", "-", data=text.encode())

    def press(self, key: str) -> None:
        self.hotkey(key)

    def hotkey(self, *keys: str) -> None:
        names = {"enter": "Return", "esc": "Escape", "space": "space", "tab": "Tab",
                 "backspace": "BackSpace", "pageup": "Page_Up", "pagedown": "Page_Down",
                 "add": "KP_Add", "subtract": "KP_Subtract", "volumeup": "XF86AudioRaiseVolume",
                 "volumedown": "XF86AudioLowerVolume", "volumemute": "XF86AudioMute"}
        args = []
        for mod in keys[:-1]:
            if mod not in ("ctrl", "alt", "shift", "win"):
                raise ValueError(f"Unsupported modifier: {mod}")
            args.extend(["-M", mod])
        _check_corner(output())
        key = keys[-1]
        _verify_recipient()
        _run("wtype", *args, "-k", names.get(key, key if len(key) == 1 else key.capitalize()))
