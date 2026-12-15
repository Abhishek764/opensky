"""Settings dialog: pick a provider, a model, paste an API key."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


from opensky import secrets
from opensky.config import PRESETS, Config, save_config
from opensky.engine import LABELS
from opensky.llm import list_models
from opensky.speech import VOICES

KEY_HELP = {
    "openai": "platform.openai.com/api-keys",
    "anthropic": "console.anthropic.com/settings/keys",
    "gemini": "aistudio.google.com/apikey",
    "openrouter": "openrouter.ai/keys",
    "xai": "console.x.ai",
    "groq": "console.groq.com/keys",
    "mistral": "console.mistral.ai/api-keys",
    "together": "api.together.ai/settings/api-keys",
    "ollama": "no key needed: run `ollama serve`",
    "lmstudio": "no key needed: start the local server in LM Studio",
}


STYLE = """
QDialog { background: #0e1020; }
QLabel { color: #eef1ff; font-size: 14px; }
QLabel#section { font-size: 17px; font-weight: 600; }
QLabel#hint { color: #9aa3c7; font-size: 12px; }
QFrame#rule { background: #2a2e4a; border: none; }
QLineEdit, QComboBox {
  color: #eef1ff; background: #191c33; border: 1px solid rgba(255,255,255,36); border-radius: 8px;
  padding: 0 10px; min-height: 34px; font-size: 14px; selection-background-color: #3b6bff;
}
QLineEdit:focus, QComboBox:focus { border-color: #6f90ff; }
QComboBox::drop-down { border: none; width: 30px; }
QComboBox::down-arrow { image: url("%s"); width: 12px; height: 12px; }
QComboBox QLineEdit { border: none; background: transparent; padding: 0; }
QComboBox QAbstractItemView { color: #eef1ff; background: #191c33; selection-background-color: #3b6bff; }
QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: #2a2e4a; }
QSlider::sub-page:horizontal { border-radius: 2px; background: #3b6bff; }
QSlider::handle:horizontal { width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: #eef1ff; }
QSlider::handle:horizontal:focus { background: #6f90ff; }
QCheckBox { color: #eef1ff; font-size: 14px; spacing: 10px; min-height: 28px; }
QCheckBox:disabled { color: #7f88b0; }
QPushButton {
  color: white; background: rgba(255,255,255,20); border: 1px solid transparent; border-radius: 10px;
  padding: 0 16px; min-height: 34px; font-size: 14px;
}
QPushButton:hover { background: rgba(255,255,255,38); }
QPushButton:focus { border-color: #6f90ff; }
QPushButton#save { background: #3b6bff; font-weight: 600; }
QPushButton#save:hover { background: #5580ff; }
QPushButton#voice { padding: 0 8px; min-height: 32px; font-size: 13px; }
QPushButton#voice:checked { background: #3b6bff; font-weight: 600; }
QPushButton#voice[state="loading"] { color: #c4cbe8; background: #2b3d80; }
QPushButton#voice[state="speaking"] { background: #ff3b6b; }
""" % (Path(__file__).parent.parent / "assets" / "chevron.svg").as_posix()
SPEED_STEP = 0.05  # seconds per slider step
VOICE_COLUMNS = 4


class SettingsDialog(QDialog):
    voice_state = Signal(str, str)  # voice, "loading" | "speaking" | "done"; comes from the speaker's thread

    def __init__(self, cfg: Config, parent=None, speaker=None) -> None:
        super().__init__(parent, Qt.WindowStaysOnTopHint)
        self.cfg = cfg
        self.speaker = speaker
        self.setWindowTitle("OpenSky settings")
        self.setStyleSheet(STYLE)
        self.setFixedWidth(720)
        self.page = QVBoxLayout(self)
        self.page.setContentsMargins(28, 24, 28, 22)
        self.page.setSpacing(18)

        self.provider = QComboBox()
        for name in sorted(PRESETS, key=lambda name: LABELS.get(name, name).lower()):
            self.provider.addItem(LABELS.get(name, name), name)
        self.provider.setCurrentIndex(self.provider.findData(cfg.provider if cfg.provider in PRESETS else "openai"))
        self.provider.currentIndexChanged.connect(self._provider_changed)
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.setInsertPolicy(QComboBox.NoInsert)
        self.model = self.model_box.lineEdit()
        self.model.setText(cfg.model or "")
        fetch = QPushButton("Fetch models")
        fetch.setToolTip("List the models your key can use")
        fetch.setAutoDefault(False)
        fetch.clicked.connect(self._fetch_models)
        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        model_row.addWidget(self.model_box, 1)
        model_row.addWidget(fetch)
        self.base_url = QLineEdit(cfg.base_url or "")
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key_help = self._hint("")
        form = self._section("Model", "What sees your screen and decides what to do.")
        form.addRow(self._label("Provider"), self.provider)
        form.addRow(self._label("Model"), model_row)
        form.addRow(self._label("API key"), self.key)
        form.addRow(self._label(""), self.key_help)
        form.addRow(self._label("Endpoint"), self.base_url)

        self.mouse_speed = cfg.mouse_speed  # kept exact unless the slider moves
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(0, round(2.0 / SPEED_STEP))
        self.speed.setValue(round(cfg.mouse_speed / SPEED_STEP))
        self.speed_text = QLabel()
        self.speed_text.setFixedWidth(120)
        self.speed.valueChanged.connect(self._speed_moved)
        self._show_speed(cfg.mouse_speed)
        speed_row = QHBoxLayout()
        speed_row.setSpacing(14)
        speed_row.addWidget(self.speed, 1)
        speed_row.addWidget(self.speed_text)
        self.confirm_all = QCheckBox("Review every action, not only risky ones")
        self.confirm_all.setChecked(cfg.confirm_all_actions)
        self.selection = QCheckBox("Read selected text when summoned")
        self.selection.setChecked(cfg.grab_selection)
        form = self._section("While it works", "Esc twice stops a task at any moment.")
        form.addRow(self._label("Cursor speed"), speed_row)
        form.addRow(self.confirm_all)
        form.addRow(self.selection)

        self.speak = QCheckBox("Say captions out loud")
        self.speak.setChecked(cfg.speak_captions)
        self.speak.setEnabled(speaker is not None)
        form = self._section("Voice", "Click a name to hear it." if speaker is not None else "Not installed yet.")
        form.addRow(self.speak)
        self.voices = QButtonGroup(self)
        if speaker is None:
            form.addRow(self._hint('Run pip install "opensky[speak]", then restart OpenSky.'))
        else:
            form.addRow(self._voice_grid())
            self.voice_state.connect(self._show_voice_state)
            self.finished.connect(lambda _result: speaker.hush())

        save, cancel = QPushButton("Save"), QPushButton("Cancel")
        save.setObjectName("save")
        save.setDefault(True)
        save.clicked.connect(self._save)
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        self.page.addLayout(buttons)
        self._provider_changed()

    # -- layout ----------------------------------------------------------------

    @staticmethod
    def _label(text: str) -> QLabel:
        label = QLabel(text)
        label.setFixedWidth(92)  # the same in every group, so the fields line up
        return label

    @staticmethod
    def _hint(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        return label

    def _section(self, title: str, hint: str) -> QFormLayout:
        """A titled group: its name on the left, its settings on the right, and a line below it."""
        name = QLabel(title)
        name.setObjectName("section")
        about = QVBoxLayout()
        about.setSpacing(4)
        about.addWidget(name)
        about.addWidget(self._hint(hint))
        about.addStretch(1)
        left = QWidget()
        left.setFixedWidth(160)
        left.setLayout(about)
        about.setContentsMargins(0, 4, 0, 0)
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(9)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        row = QHBoxLayout()
        row.setSpacing(24)
        row.addWidget(left)
        row.addLayout(form, 1)
        self.page.addLayout(row)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        self.page.addWidget(rule)
        return form

    def _voice_grid(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(8)
        names = VOICES if self.cfg.speaker_voice in VOICES else (self.cfg.speaker_voice, *VOICES)
        for i, name in enumerate(names):
            button = QPushButton(name.replace("_", " ").title())
            button.setObjectName("voice")
            button.setProperty("voice", name)
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setChecked(name == self.cfg.speaker_voice)
            self.voices.addButton(button)
            grid.addWidget(button, i // VOICE_COLUMNS, i % VOICE_COLUMNS)
        self.voices.buttonClicked.connect(self._hear)
        return grid

    # -- behaviour -------------------------------------------------------------

    def _speed_moved(self, steps: int) -> None:
        self._show_speed(steps * SPEED_STEP)

    def _show_speed(self, seconds: float) -> None:
        self.mouse_speed = round(seconds, 3)
        self.speed_text.setText(f"{self.mouse_speed:g} s per move" if self.mouse_speed else "Instant")

    def _hear(self, button: QPushButton) -> None:
        voice = button.property("voice")

        def tell(state: str) -> None:
            try:
                self.voice_state.emit(voice, state)
            except RuntimeError:  # the window is gone
                pass

        self.speaker.preview(voice, tell)

    def _show_voice_state(self, voice: str, state: str) -> None:
        for button in self.voices.buttons():
            if button.property("voice") == voice:
                button.setProperty("state", state)
                button.style().unpolish(button)  # Qt reads the property again only when it styles anew
                button.style().polish(button)

    def _provider_changed(self, _index: int = 0) -> None:
        provider = self.provider.currentData()
        base, model, _ = PRESETS[provider]
        self.model.setPlaceholderText(model or "required: the provider's model id")
        self.base_url.setPlaceholderText(base)
        stored = secrets.get_key(provider)
        self.key.setPlaceholderText("saved in your keychain" if stored else "paste your key")
        self.key_help.setText(KEY_HELP.get(provider, ""))

    def _fetch_models(self) -> None:
        provider = self.provider.currentData()
        base = self.base_url.text().strip() or PRESETS[provider][0]
        key = self.key.text().strip() or secrets.get_key(provider) or ""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            models = list_models(base, key)
        except Exception as e:
            QMessageBox.warning(self, "OpenSky", f"Couldn't list models: {e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        current = self.model.text()
        self.model_box.clear()
        self.model_box.addItems(models)
        self.model.setText(current)
        self.model_box.showPopup()

    def _save(self) -> None:
        provider = self.provider.currentData()
        if provider != self.cfg.provider:
            self.cfg.model = None
            self.cfg.base_url = None
        self.cfg.provider = provider
        self.cfg.model = self.model.text().strip() or None
        self.cfg.base_url = self.base_url.text().strip() or None
        self.cfg.mouse_speed = self.mouse_speed
        self.cfg.confirm_all_actions = self.confirm_all.isChecked()
        self.cfg.grab_selection = self.selection.isChecked()
        self.cfg.speak_captions = self.speak.isChecked()
        if self.voices.checkedButton() is not None:
            self.cfg.speaker_voice = self.speaker.voice = self.voices.checkedButton().property("voice")
        if self.key.text().strip():
            secrets.set_key(provider, self.key.text().strip())
        save_config(self.cfg)
        self.accept()
