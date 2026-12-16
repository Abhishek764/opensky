from PIL import Image

from conftest import FakeTime, make_shot

from opensky.screen import Screenshot
from opensky.tools import APP_START, NO_CHANGE, QUIET, SCHEMAS, ToolBox


def box(executor, overlay=None):
    b = ToolBox(executor, capture=lambda: make_shot(scale=2.0), overlay=overlay, sleep=lambda s: None)
    b.look()
    return b


def test_schema_names_unique():
    names = [s["function"]["name"] for s in SCHEMAS]
    assert len(names) == len(set(names))


def test_click_variants(executor, overlay):
    b = box(executor, overlay)
    b.call("click", {"x": 10, "y": 10})
    b.call("double_click", {"x": 10, "y": 10})
    b.call("right_click", {"x": 10, "y": 10})
    assert executor.calls == [
        ("click", 20, 20, "left", 1),
        ("click", 20, 20, "left", 2),
        ("click", 20, 20, "right", 1),
    ]
    assert overlay.calls[0] == ("pulse", 20, 20)


def test_annotate_scales_sizes(executor, overlay):
    b = box(executor, overlay)
    r = b.call("annotate", {"shape": "circle", "x": 10, "y": 5, "w": 20, "h": 10, "text": "here"})
    assert not r.acted
    assert overlay.calls == [("annotate", "circle", {"x": 20, "y": 10, "w": 40, "h": 20}, "here", "#ff3b6b")]


def test_point_and_say_do_not_act(executor, overlay):
    b = box(executor, overlay)
    assert not b.call("point", {"x": 1, "y": 1, "label": "Mute"}).acted
    assert not b.call("say", {"text": "Opening settings"}).acted
    assert executor.calls == []


def test_screenshot_returns_image(executor):
    r = box(executor).call("screenshot", {})
    assert r.screenshot is not None


def test_unknown_tool(executor):
    assert "Unknown tool" in box(executor).call("format_disk", {}).text


def test_wait_is_capped(executor):
    slept = []
    b = ToolBox(executor, capture=make_shot, sleep=slept.append)
    b.call("wait", {"seconds": 999})
    assert slept == [10]


def test_style_captions(executor):
    calls = []

    class Ov:
        def style(self, background, color):
            calls.append((background, color))

    b = ToolBox(executor, capture=make_shot, overlay=Ov(), sleep=lambda s: None)
    assert not b.call("style_captions", {"background": "yellow", "color": "black"}).acted
    assert calls == [("yellow", "black")]


def _screens(time, frames):
    """A capture that plays `frames`, a list of (from this time on, colour), against the fake clock."""
    def capture():
        colour = [c for t, c in frames if time.now >= t][-1]
        return Screenshot(Image.new("RGB", (100, 50), colour), 1.0, 0, 0)
    return capture


def test_settle_looks_soon_after_a_small_change(executor):
    time = FakeTime()
    b = ToolBox(executor, capture=_screens(time, [(0, "white")]), sleep=time.sleep, clock=time.clock)
    b.look()
    b.settle(1.5)
    assert NO_CHANGE <= time.now < NO_CHANGE + 0.1


def test_settle_waits_for_a_big_change_to_finish(executor):
    time = FakeTime()
    frames = [(0, "white"), (0.1, "grey"), (0.2, "black"), (0.3, "blue")]  # a menu animating open
    b = ToolBox(executor, capture=_screens(time, frames), sleep=time.sleep, clock=time.clock)
    b.look()
    shot = b.settle(1.5)
    assert shot.image.getpixel((0, 0)) == (0, 0, 255)  # the finished screen, not a frame mid-way
    assert 0.3 + QUIET <= time.now < 0.3 + QUIET + 0.1


def test_settle_gives_up_on_a_screen_that_never_stops(executor):
    time = FakeTime()
    frames = [(i / 10, "white" if i % 2 else "black") for i in range(100)]  # a video
    b = ToolBox(executor, capture=_screens(time, frames), sleep=time.sleep, clock=time.clock)
    b.look()
    b.settle(1.5)
    assert 1.5 <= time.now < 1.6


def test_open_waits_for_the_app_to_appear(executor):
    time = FakeTime()
    frames = [(0, "white"), (1.2, "black")]  # the window shows 1.2 s after launch
    b = ToolBox(executor, capture=_screens(time, frames), sleep=time.sleep, clock=time.clock)
    b.look()
    assert b.call("open", {"target": "notepad"}).slow
    shot = b.settle(4.0, APP_START)
    assert shot.image.getpixel((0, 0)) == (0, 0, 0)
