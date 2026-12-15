"""Settings dialog: pick a provider, a model, paste an API key."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
)


from opensky import secrets
from opensky.config import PRESETS, Config, save_config
from opensky.llm import list_models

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


class SettingsDialog(QDialog):
    def __init__(self, cfg: Config, parent=None) -> None:
        super().__init__(parent, Qt.WindowStaysOnTopHint)
        self.cfg = cfg
        self.setWindowTitle("OpenSky settings")
        self.setMinimumWidth(460)
        form = QFormLayout(self)

        self.provider = QComboBox()
        self.provider.addItems(sorted(PRESETS))
        self.provider.setCurrentText(cfg.provider if cfg.provider in PRESETS else "openai")
        self.provider.currentTextChanged.connect(self._provider_changed)
        form.addRow("Provider", self.provider)

        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.setInsertPolicy(QComboBox.NoInsert)
        self.model = self.model_box.lineEdit()
        self.model.setText(cfg.model or "")
        fetch = QPushButton("Fetch models")
        fetch.setToolTip("List the models your key can use")
        fetch.clicked.connect(self._fetch_models)
        model_row = QHBoxLayout()
        model_row.addWidget(self.model_box, 1)
        model_row.addWidget(fetch)
        form.addRow("Model", model_row)

        self.base_url = QLineEdit(cfg.base_url or "")
        form.addRow("Endpoint", self.base_url)

        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        form.addRow("API key", self.key)
        self.key_help = QLabel()
        self.key_help.setStyleSheet("color: gray;")
        form.addRow("", self.key_help)

        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.0, 2.0)
        self.speed.setSingleStep(0.05)
        self.speed.setSuffix(" s per move")
        self.speed.setValue(cfg.mouse_speed)
        form.addRow("Cursor speed", self.speed)

        self.confirm_all = QCheckBox("Review every action, not only risky ones")
        self.confirm_all.setChecked(cfg.confirm_all_actions)
        form.addRow("", self.confirm_all)

        self.selection = QCheckBox("Read selected text when summoned")
        self.selection.setChecked(cfg.grab_selection)
        form.addRow("", self.selection)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self._provider_changed(self.provider.currentText())

    def _provider_changed(self, provider: str) -> None:
        base, model, _ = PRESETS[provider]
        self.model.setPlaceholderText(model or "required: the provider's model id")
        self.base_url.setPlaceholderText(base)
        stored = secrets.get_key(provider)
        self.key.setPlaceholderText("saved in your keychain" if stored else "paste your key")
        self.key_help.setText(KEY_HELP.get(provider, ""))

    def _fetch_models(self) -> None:
        provider = self.provider.currentText()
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
        provider = self.provider.currentText()
        if provider != self.cfg.provider:
            self.cfg.model = None
            self.cfg.base_url = None
        self.cfg.provider = provider
        self.cfg.model = self.model.text().strip() or None
        self.cfg.base_url = self.base_url.text().strip() or None
        self.cfg.mouse_speed = self.speed.value()
        self.cfg.confirm_all_actions = self.confirm_all.isChecked()
        self.cfg.grab_selection = self.selection.isChecked()
        if self.key.text().strip():
            secrets.set_key(provider, self.key.text().strip())
        save_config(self.cfg)
        self.accept()
