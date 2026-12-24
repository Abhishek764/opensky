from types import SimpleNamespace

import pytest

from opensky import actions
from opensky.actions import Executor
from opensky.config import Config


class FakeMouse:
    """Stands in for pyautogui: records what it is told, and where the pointer is."""

    def __init__(self, at=(0, 0)):
        self.at, self.path, self.clicks = at, [], []

    def position(self):
        return self.at

    def moveTo(self, x, y, _pause=True):
        self.at = (x, y)
        self.path.append(self.at)

    def click(self, x, y, clicks=1, interval=0.0, button="left"):
        self.clicks.append((x, y, clicks, interval, button))


@pytest.fixture
def clock(monkeypatch):
    now = SimpleNamespace(t=100.0)
    monkeypatch.setattr(actions.time, "monotonic", lambda: now.t)
    monkeypatch.setattr(actions.time, "sleep", lambda s: setattr(now, "t", now.t + s))
    return now


def _executor(monkeypatch, mouse, speed):
    ex = Executor(speed)
    monkeypatch.setattr(ex, "_gui", lambda: mouse)
    return ex


def test_the_pointer_glides_in_many_small_steps_and_lands_exactly(monkeypatch, clock):
    mouse = FakeMouse()
    _executor(monkeypatch, mouse, 0.15).click(1501, 803)
    assert mouse.at == (1501, 803)
    assert len(mouse.path) >= 12  # pyautogui's own tween makes this move in 4 jumps
    assert all(b[0] >= a[0] and b[1] >= a[1] for a, b in zip(mouse.path, mouse.path[1:]))  # never backwards


def test_a_move_takes_the_time_the_user_set(monkeypatch, clock):
    start = clock.t
    _executor(monkeypatch, FakeMouse(), 0.15).click(900, 500)
    assert 0.15 <= clock.t - start < 0.17


def test_speed_zero_jumps_there_at_once(monkeypatch, clock):
    mouse, start = FakeMouse(), clock.t
    _executor(monkeypatch, mouse, 0).click(900, 500)
    assert mouse.path == [(900, 500)] and clock.t == start


def test_clicks_are_instant_unless_the_user_slows_them_down():
    assert Config().mouse_speed == 0 and Executor().mouse_speed == 0


def test_only_a_double_click_waits_between_clicks(monkeypatch, clock):
    mouse = FakeMouse()
    ex = _executor(monkeypatch, mouse, 0)
    ex.click(1, 2)
    ex.click(1, 2, clicks=2)
    assert [c[2:4] for c in mouse.clicks] == [(1, 0.0), (2, 0.06)]
