from pathlib import Path

import pytest

from opensky.apps import find, quick_open

START_MENU = [Path(p) for p in (
    "Programs/Google Chrome.lnk",
    "Programs/Firefox.lnk",
    "Programs/Zoom/Zoom Workplace.lnk",
    "Programs/Zoom/Uninstall Zoom.lnk",
    "Programs/Spotify.lnk",
)]
REGISTRY = {"chrome.exe": r"C:\Program Files\Google\Chrome\Application\chrome.exe", "winword.exe": r"C:\Office\WINWORD.EXE"}


def look(name):
    return find(name, shortcuts=lambda: START_MENU, app_path=REGISTRY.get, which=lambda exe: None)


@pytest.mark.parametrize("spoken, expected", [
    ("chrome", REGISTRY["chrome.exe"]),
    ("Google Chrome", REGISTRY["chrome.exe"]),
    ("the chrome browser", REGISTRY["chrome.exe"]),
    ("word", REGISTRY["winword.exe"]),
    ("firefox", "Programs/Firefox.lnk"),
    ("zoom", "Programs/Zoom/Zoom Workplace.lnk"),
    ("Spotify app", "Programs/Spotify.lnk"),
])
def test_spoken_names_find_the_right_program(spoken, expected):
    assert Path(look(spoken)) == Path(expected)


def test_unknown_app_is_none_not_a_guess():
    assert look("photoshop") is None


def test_open_command_runs_without_the_model():
    assert quick_open("open chrome", find_app=look) == ("chrome", REGISTRY["chrome.exe"])
    assert quick_open("Launch Firefox.", find_app=look)[1] == str(Path("Programs/Firefox.lnk"))


@pytest.mark.parametrize("text", [
    "open chrome and search for cats",
    "open the file in word",
    "open photoshop",
    "write who are you",
])
def test_anything_more_goes_to_the_model(text):
    assert quick_open(text, find_app=look) is None
