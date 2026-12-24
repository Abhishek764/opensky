"""Exercise the public capture and action paths without a compositor or input device."""
import io
import sys
from types import SimpleNamespace

import pytest
from PIL import Image

from opensky import hyprland
from opensky.actions import Executor
from opensky.screen import capture

MONITOR = dict(name="DP-1", width=2560, height=1440, x=0, y=0, transform=0, scale=1.25)


@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.setattr(hyprland, "enabled", lambda: True)
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "fake")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-test")
    replies = {"monitors": [MONITOR], "cursorpos": {"x": 1024, "y": 576}}
    monkeypatch.setattr(hyprland, "_query", replies.__getitem__)
    monkeypatch.setattr(hyprland.time, "sleep", lambda _: None)
    return replies


def test_capture_and_click_apply_each_scale_once(desktop, monkeypatch):
    image = io.BytesIO()
    Image.new("RGB", (2560, 1440)).save(image, "PPM")
    commands = []

    def run(*args):
        commands.append(args)
        return image.getvalue()

    monkeypatch.setattr(hyprland, "_run", run)
    events = []
    mouse = SimpleNamespace(write=lambda *event: events.append(event), syn=lambda: None)
    monkeypatch.setattr(hyprland.Desktop, "_device", lambda self: mouse)
    codes = SimpleNamespace(EV_KEY=1, BTN_LEFT=272, BTN_RIGHT=273, BTN_MIDDLE=274)
    monkeypatch.setitem(sys.modules, "evdev", SimpleNamespace(ecodes=codes))
    shot = capture(max_width=1280, grid=False)
    executor = Executor()
    executor.click(*shot.to_screen(640, 360))
    assert commands == [("grim", "-o", "DP-1", "-t", "ppm", "-"),
                        ("hyprctl", "dispatch", "hl.dsp.cursor.move({x=1024,y=576})")]
    assert executor.cursor() == (1280, 720)
    assert events == [(1, 272, 1), (1, 272, 0)]
    desktop["cursorpos"] = {"x": 800, "y": 500}
    with pytest.raises(RuntimeError, match="missed"):
        executor.click(1280, 720)
    assert len(events) == 2


def test_ambiguous_monitor_layout_refused_before_capture(desktop):
    desktop["monitors"] = [MONITOR, dict(MONITOR, x=2048)]
    with pytest.raises(RuntimeError, match="one unrotated"):
        capture()


def test_keyboard_uses_stdin_for_text_and_arguments_for_shortcuts(desktop, monkeypatch):
    calls = []
    monkeypatch.setattr(hyprland, "_run", lambda *args, data=None: calls.append((args, data)))
    executor = Executor()
    executor.type_text("--café")
    executor.press(["control", "l"])
    executor.press(["enter"])
    assert calls == [(("wtype", "-"), "--café".encode()),
                     (("wtype", "-M", "ctrl", "-k", "l"), None),
                     (("wtype", "-k", "Return"), None)]


def test_switch_checks_compositor_state(desktop, monkeypatch):
    commands = []
    monkeypatch.setattr(hyprland, "_run", lambda *args: commands.append(args))
    desktop["activeworkspace"] = {"id": 4}
    hyprland.switch_workspace(4)
    assert commands == [("hyprctl", "dispatch", 'hl.dsp.focus({workspace="4"})')]
    with pytest.raises(RuntimeError, match="Could not switch"):
        hyprland.switch_workspace(5)


@pytest.mark.parametrize("x,y", [(0, 0), (2047, 1151)])
def test_corner_prevents_keyboard_and_motion(desktop, monkeypatch, x, y):
    desktop["cursorpos"] = {"x": x, "y": y}
    monkeypatch.setattr(hyprland, "_run", lambda *args, **kwargs: pytest.fail("unexpected input"))
    executor = Executor()
    with pytest.raises(hyprland.FailSafeException):
        executor.type_text("should not be typed")
    with pytest.raises(hyprland.FailSafeException):
        executor.move(500, 500)


def test_backend_is_opt_in(monkeypatch):
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "fake")
    monkeypatch.delenv("OPENSKY_HYPRLAND", raising=False)
    assert not hyprland.enabled()


@pytest.mark.parametrize("payload, expected", [(b"hello", "hello"), (b"image\x00data", None), (b"\xff", None)])
def test_selection_never_replays_the_clipboard(desktop, monkeypatch, payload, expected):
    from opensky.context import grab_selection

    def read(argv, **kwargs):
        assert argv == ["wl-paste", "--primary", "--no-newline", "--type", "text"]
        return SimpleNamespace(stdout=payload)

    monkeypatch.setattr(hyprland.subprocess, "run", read)
    assert grab_selection() == expected


def test_downloads_opens_only_the_configured_directory(monkeypatch, tmp_path):
    from opensky import actions

    monkeypatch.setattr(actions.sys, "platform", "linux")
    folder = tmp_path / "My Downloads"
    folder.mkdir()
    calls = []
    monkeypatch.setattr(actions.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=str(folder)))
    monkeypatch.setattr(actions.subprocess, "Popen", calls.append)
    Executor().open("Downloads")
    assert calls == [["xdg-open", str(folder)]]


@pytest.mark.parametrize("active, focus, expected", [(42, 1, True), (43, 1, False), (42, 55, False)])
def test_keyboard_repair_only_for_active_bar_without_focus(monkeypatch, active, focus, expected):
    from opensky.engine import _focus_bar

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "fake")
    calls = []
    window = SimpleNamespace(
        get_full_property=lambda *_: SimpleNamespace(value=b"OpenSky"),
        get_wm_class=lambda: ("opensky", "opensky"),
        set_input_focus=lambda *_: calls.append("focus"),
    )
    root = SimpleNamespace(get_full_property=lambda *_: SimpleNamespace(value=[active]))
    connection = SimpleNamespace(
        screen=lambda: SimpleNamespace(root=root),
        intern_atom=lambda name: name,
        create_resource_object=lambda *_: window,
        get_input_focus=lambda: SimpleNamespace(focus=focus),
        sync=lambda: None,
        close=lambda: calls.append("close"),
    )
    monkeypatch.setitem(sys.modules, "Xlib", SimpleNamespace(
        display=SimpleNamespace(Display=lambda: connection),
        Xatom=SimpleNamespace(WINDOW=33),
        X=SimpleNamespace(AnyPropertyType=0, NONE=0, PointerRoot=1, RevertToPointerRoot=1, CurrentTime=0),
    ))
    _focus_bar(None, {"window": 42})
    assert calls == (["focus", "close"] if expected else ["close"])


@pytest.mark.parametrize("key, symbol", [
    ("add", "KP_Add"), ("subtract", "KP_Subtract"), ("volumeup", "XF86AudioRaiseVolume"),
    ("volumedown", "XF86AudioLowerVolume"), ("volumemute", "XF86AudioMute"),
])
def test_quick_command_keysyms(desktop, monkeypatch, key, symbol):
    calls = []
    monkeypatch.setattr(hyprland, "_run", lambda *argv: calls.append(argv))
    Executor().press([key])
    assert calls == [("wtype", "-k", symbol)]


def test_input_check_requires_read_and_write(desktop, monkeypatch):
    import os

    monkeypatch.setattr(hyprland.shutil, "which", lambda _: "/bin/wtype")
    monkeypatch.setattr(os, "access", lambda path, flags: flags == os.W_OK)
    with pytest.raises(RuntimeError, match="read and write"):
        hyprland.check_input()


@pytest.mark.parametrize("action", ["click", "drag"])
def test_corner_after_move_prevents_button_down(desktop, monkeypatch, action):
    codes = SimpleNamespace(EV_KEY=1, BTN_LEFT=272, BTN_RIGHT=273, BTN_MIDDLE=274)
    monkeypatch.setitem(sys.modules, "evdev", SimpleNamespace(ecodes=codes))
    mouse = SimpleNamespace(write=lambda *_: pytest.fail("button pressed"))
    monkeypatch.setattr(hyprland.Desktop, "_device", lambda self: mouse)
    monkeypatch.setattr(hyprland, "_run", lambda *_: desktop.update(cursorpos={"x": 0, "y": 0}))
    with pytest.raises(hyprland.FailSafeException):
        if action == "click":
            Executor().click(0, 0)
        else:
            Executor().drag(0, 0, 500, 500)


def test_downloads_cannot_alias_home(monkeypatch, tmp_path):
    from opensky import actions

    monkeypatch.setattr(actions.sys, "platform", "linux")
    monkeypatch.setattr(actions.os.path, "expanduser", lambda _: str(tmp_path))
    monkeypatch.setattr(actions.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=str(tmp_path) + "/."))
    monkeypatch.setattr(actions.subprocess, "Popen", lambda *_: pytest.fail("opened home"))
    with pytest.raises(ValueError, match="unavailable"):
        Executor().open("Downloads")


@pytest.mark.parametrize("fail_sync", [False, True])
def test_broken_mouse_is_discarded_on_release(desktop, monkeypatch, fail_sync):
    codes = SimpleNamespace(EV_KEY=1, BTN_LEFT=272, BTN_RIGHT=273, BTN_MIDDLE=274)
    monkeypatch.setitem(sys.modules, "evdev", SimpleNamespace(ecodes=codes))
    monkeypatch.setattr(hyprland, "_run", lambda *_: None)
    closed = []
    released = False

    def write(kind, code, value):
        nonlocal released
        released = value == 0
        if released and not fail_sync:
            raise OSError("release failed")

    def sync():
        if released:
            raise OSError("sync failed")

    device = hyprland.Desktop()
    device._mouse = SimpleNamespace(write=write, syn=sync, close=lambda: closed.append(True))
    with pytest.raises(OSError):
        device.click(1280, 720, 1, 0, "left")
    assert device._mouse is None and closed == [True]
