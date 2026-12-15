"""What the user is looking at when they summon OpenSky: active window and selected text."""

from __future__ import annotations

import sys
import time


def active_window_title() -> str | None:
    try:
        import pygetwindow as gw  # ships with pyautogui on Windows

        w = gw.getActiveWindow()
        return (w.title or None) if w else None
    except Exception:
        return None


def foreground_handle() -> int | None:
    if sys.platform != "win32":
        return None
    import ctypes

    return ctypes.windll.user32.GetForegroundWindow() or None


def focus_handle(handle: int | None) -> None:
    """Give keyboard focus back to the app the user was working in."""
    if sys.platform != "win32" or not handle:
        return
    import ctypes

    ctypes.windll.user32.SetForegroundWindow(handle)


def grab_selection() -> str | None:
    """Copy the current selection without losing the user's clipboard."""
    try:
        import pyautogui
        import pyperclip
    except Exception:
        return None
    try:
        old = pyperclip.paste()
    except Exception:
        old = None
    sentinel = f"__opensky_{time.time_ns()}__"
    try:
        pyperclip.copy(sentinel)
        pyautogui.keyUp("alt")
        pyautogui.keyUp("shift")
        pyautogui.hotkey("command" if sys.platform == "darwin" else "ctrl", "c")
        time.sleep(0.15)
        text = pyperclip.paste()
    except Exception:
        text = sentinel
    finally:
        if old is not None:
            try:
                pyperclip.copy(old)
            except Exception:
                pass
    if not text or text == sentinel:
        return None
    return text[:4000]
