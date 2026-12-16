from opensky.elements import Element, Node, flatten, lines
from opensky.screen import Screenshot
from PIL import Image

SCREEN = (0, 0, 1920, 1080)
ME = 10


def node(control_type, name, rect, pid=ME, password=False, enabled=True, children=()):
    return Node(control_type, name, "", enabled, password, pid, rect, list(children))


def test_lists_the_controls_of_the_app_in_reading_order():
    window = node(50032, "Sign in", (0, 0, 400, 300), children=[
        node(50004, "User", (0, 10, 100, 30)),
        node(50020, "Welcome back", (0, 40, 100, 60)),  # plain text: not a control
        node(50000, "OK", (0, 80, 50, 100), enabled=False),
    ])
    assert [(e.role, e.name, e.enabled) for e in flatten(window, ME, SCREEN)] == [
        ("field", "User", True), ("button", "OK", False)]


def test_never_lists_password_fields_other_apps_or_what_the_screen_does_not_show():
    window = node(50032, "Sign in", (0, 0, 400, 300), children=[
        node(50004, "Password", (0, 40, 100, 60), password=True, children=[node(50000, "Reveal", (80, 40, 100, 60))]),
        node(50000, "Injected", (0, 120, 50, 140), pid=ME + 1),
        node(50000, "Off screen", (3000, 0, 3100, 20)),
        node(50000, "No size", (5, 5, 5, 5)),
        node(50000, "OK", (0, 80, 50, 100)),
    ])
    assert [e.name for e in flatten(window, ME, SCREEN)] == ["OK"]


def test_unnamed_buttons_are_left_out_but_unnamed_fields_kept():
    window = node(50032, "", (0, 0, 400, 300), children=[node(50000, "", (0, 0, 10, 10)), node(50004, "", (0, 20, 90, 40))])
    assert [e.role for e in flatten(window, ME, SCREEN)] == ["field"]


def test_lines_give_each_control_in_screenshot_pixels():
    shot = Screenshot(Image.new("RGB", (960, 540)), scale=2.0, left=0, top=0)
    elements = [Element("button", "Send", True, (800, 600, 840, 640)), Element("field", "", False, (0, 0, 100, 20))]
    assert lines(elements, shot) == '#1 button "Send" @410,310\n#2 field @25,5 (disabled)'
