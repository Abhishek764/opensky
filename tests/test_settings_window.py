import os

import pytest
import shiboken6

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no display needed

from PySide6.QtWidgets import QApplication  # noqa: E402

from opensky.config import Config  # noqa: E402
from opensky.ui import settings  # noqa: E402


class FakeSpeaker:
    voice = "alba"

    def __init__(self):
        self.heard, self.hushed = [], 0

    def preview(self, voice, on_state):
        self.heard.append(voice)
        on_state("speaking")

    def hush(self):
        self.hushed += 1


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch):
    saved, made = [], []
    monkeypatch.setattr(settings, "save_config", saved.append)

    def make(speaker=None, **cfg):
        dialog = settings.SettingsDialog(Config(provider="ollama", **cfg), speaker=speaker)
        dialog.saved = saved
        made.append(dialog)
        return dialog

    yield make
    for dialog in made:  # a window that outlives the app crashes Python on its way out
        shiboken6.delete(dialog)


def pick(dialog, voice):
    next(b for b in dialog.voices.buttons() if b.property("voice") == voice).click()


def test_clicking_a_voice_plays_it_and_saving_keeps_it(window):
    speaker = FakeSpeaker()
    dialog = window(speaker)
    pick(dialog, "marius")
    pick(dialog, "marius")  # again, to hear it again
    assert speaker.heard == ["marius", "marius"]
    assert dialog.cfg.speaker_voice == speaker.voice == "alba"  # not until it is saved
    dialog._save()
    assert dialog.saved[-1].speaker_voice == speaker.voice == "marius"


def test_closing_without_saving_changes_nothing_and_stops_the_voice(window):
    speaker = FakeSpeaker()
    dialog = window(speaker)
    pick(dialog, "eve")
    dialog.reject()
    assert dialog.cfg.speaker_voice == speaker.voice == "alba"
    assert dialog.saved == [] and speaker.hushed == 1


def test_saving_keeps_what_the_window_does_not_show_exactly(window):
    dialog = window(FakeSpeaker(), mouse_speed=0.12, speaker_voice="my-own.wav", model="gemma4:latest")
    dialog._save()
    cfg = dialog.saved[-1]
    assert (cfg.provider, cfg.model) == ("ollama", "gemma4:latest")
    assert cfg.mouse_speed == 0.12 and cfg.speaker_voice == "my-own.wav"


def test_without_the_speak_extra_there_are_no_voices_to_pick(window):
    dialog = window()
    assert dialog.voices.buttons() == [] and not dialog.speak.isEnabled()
    dialog._save()
    assert dialog.saved[-1].speaker_voice == "alba"
