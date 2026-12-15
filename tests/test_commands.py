import pytest

from opensky.commands import parse


@pytest.mark.parametrize("said, steps", [
    ("Make it bigger.", [("press", ["ctrl", "add"])]),
    ("zoom out", [("press", ["ctrl", "subtract"])]),
    ("Scroll down.", [("scroll", -5)]),
    ("scroll up a lot", [("scroll", 15)]),
    ("Go back.", [("press", ["alt", "left"])]),
    ("Open a new tab, please.", [("press", ["ctrl", "t"])]),
    ("close the tab", [("press", ["ctrl", "w"])]),
    ("Press enter.", [("press", ["enter"])]),
    ("Undo that.", [("press", ["ctrl", "z"])]),
    ("Can you save it?", [("press", ["ctrl", "s"])]),
    ("Volume up.", [("press", ["volumeup"])] * 5),
    ("Show the desktop.", [("press", ["win", "d"])]),
])
def test_everyday_commands_need_no_model(said, steps):
    command = parse(said)
    assert command is not None and command.steps == steps


@pytest.mark.parametrize("said, typed", [
    ("Write who are you.", "who are you"),
    ("type Hello World", "Hello World"),
    ("Type: see you at 5?", "see you at 5?"),
])
def test_write_and_type_put_the_words_where_the_cursor_is(said, typed):
    assert parse(said).steps == [("type", typed)]


@pytest.mark.parametrize("said", [
    "write an email to Sam about Friday",
    "write me a poem",
    "make the title bigger in my slides",
    "open chrome and search for cats",
    "what's on my screen",
    "",
])
def test_anything_more_goes_to_the_model(said):
    assert parse(said) is None
