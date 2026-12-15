import json

from conftest import make_shot

from opensky.tools import SCHEMAS, ToolBox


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


def relative_box(executor, overlay=None):
    b = box(executor, overlay)  # the screenshot is 100x50, the screen twice that
    b.relative = True
    return b


def test_a_model_that_counts_to_1000_clicks_the_right_place(executor):
    b = relative_box(executor)
    b.call("click", {"x": 500, "y": 500})
    b.call("drag", {"x": 0, "y": 0, "x2": 1000, "y2": 1000})
    assert executor.calls == [("click", 100, 50, "left", 1), ("drag", 0, 0, 198, 98)]  # kept on the screen


def test_drawing_is_scaled_for_it_too(executor, overlay):
    relative_box(executor, overlay).call("annotate", {"shape": "box", "x": 100, "y": 100, "w": 500, "h": 500})
    assert overlay.calls == [("annotate", "box", {"x": 20, "y": 10, "w": 100, "h": 50}, "", "#ff3b6b")]


def test_the_tools_say_which_scale_to_use(executor):
    b = box(executor)
    assert "pixels" in json.dumps(b.schemas()) and "1000" not in json.dumps(b.schemas())
    b.relative = True
    assert "pixels" not in json.dumps(b.schemas()) and "1000" in json.dumps(b.schemas())
    b.relative = False
    assert "pixels" in json.dumps(b.schemas())  # the shared descriptions were not changed
