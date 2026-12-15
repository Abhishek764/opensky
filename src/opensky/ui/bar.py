"""The floating command bar: type or speak, see progress, approve or stop."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from opensky.ui.native import exclude_from_capture

WIDTH = 680

STYLE = """
#panel { background: rgba(14, 16, 32, 238); border: 1px solid rgba(255,255,255,30); border-radius: 18px; }
QLineEdit { background: transparent; border: none; color: white; font-size: 17px; padding: 6px 4px; }
QLabel#status { color: #9aa3c7; font-size: 12px; }
QLabel#answer { color: #eef1ff; font-size: 14px; }
QLabel#context { color: #7f88b0; font-size: 11px; }
QLabel#confirm { color: #ffd27a; font-size: 13px; }
QPushButton { color: white; background: rgba(255,255,255,18); border: none; border-radius: 10px; padding: 7px 12px; font-size: 13px; }
QPushButton:hover { background: rgba(255,255,255,34); }
QPushButton#send { background: #3b6bff; }
QPushButton#stop { background: #ff3b6b; }
QPushButton#allow { background: #2fbf71; }
QPushButton#mic[recording="true"] { background: #ff3b6b; }
"""


class CommandBar(QWidget):
    submitted = Signal(str)
    stop_clicked = Signal()
    mic_clicked = Signal()
    confirm_answer = Signal(bool)
    new_chat = Signal()
    settings_clicked = Signal()

    def __init__(self, voice_enabled: bool) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self.setFixedWidth(WIDTH)

        panel = QFrame(self)
        panel.setObjectName("panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)

        lay = QVBoxLayout(panel)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)

        row = QHBoxLayout()
        logo = QLabel("◐")
        logo.setStyleSheet("color:#ff3b6b; font-size:20px;")
        self.input = QLineEdit()
        self.input.setPlaceholderText("Tell OpenSky what to do…")
        self.input.returnPressed.connect(self._submit)
        self.mic = QPushButton("🎙")
        self.mic.setObjectName("mic")
        self.mic.setToolTip("Hold a thought: click to talk, click again to send")
        self.mic.clicked.connect(self.mic_clicked)
        self.mic.setVisible(voice_enabled)
        self.send = QPushButton("Go")
        self.send.setObjectName("send")
        self.send.clicked.connect(self._submit)
        self.stop = QPushButton("Stop")
        self.stop.setObjectName("stop")
        self.stop.clicked.connect(self.stop_clicked)
        self.stop.hide()
        reset = QPushButton("＋")
        reset.setToolTip("New conversation")
        reset.clicked.connect(self.new_chat)
        gear = QPushButton("⚙")
        gear.setToolTip("Settings: provider, model, API key")
        gear.clicked.connect(self.settings_clicked)
        for w in (logo, self.input, self.mic, self.send, self.stop, reset, gear):
            row.addWidget(w)
        row.setStretch(1, 1)
        lay.addLayout(row)

        self.context = QLabel()
        self.context.setObjectName("context")
        self.context.hide()
        lay.addWidget(self.context)

        self.status = QLabel("Ready · Esc Esc stops · move the mouse to take over")
        self.status.setObjectName("status")
        lay.addWidget(self.status)

        self.answer = QLabel()
        self.answer.setObjectName("answer")
        self.answer.setWordWrap(True)
        self.answer.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.answer.hide()
        lay.addWidget(self.answer)

        confirm_row = QHBoxLayout()
        self.confirm_label = QLabel()
        self.confirm_label.setObjectName("confirm")
        self.confirm_label.setWordWrap(True)
        allow = QPushButton("Allow")
        allow.setObjectName("allow")
        allow.clicked.connect(lambda: self._answer(True))
        deny = QPushButton("Deny")
        deny.clicked.connect(lambda: self._answer(False))
        confirm_row.addWidget(self.confirm_label, 1)
        confirm_row.addWidget(allow)
        confirm_row.addWidget(deny)
        self.confirm_box = QWidget()
        self.confirm_box.setLayout(confirm_row)
        self.confirm_box.hide()
        lay.addWidget(self.confirm_box)

    # -- behaviour -------------------------------------------------------------

    def place(self) -> None:
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        self.move(geo.x() + (geo.width() - self.width()) // 2, geo.y() + 60)

    def summon(self, context: str | None) -> None:
        self.context.setText(context or "")
        self.context.setVisible(bool(context))
        self.place()
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()
        self.input.selectAll()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        exclude_from_capture(self)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and not self.stop.isVisible():
            self.hide()
        else:
            super().keyPressEvent(event)

    def _submit(self) -> None:
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.submitted.emit(text)

    def _answer(self, ok: bool) -> None:
        self.confirm_box.hide()
        self.adjustSize()
        self.confirm_answer.emit(ok)

    def set_running(self, running: bool) -> None:
        self.stop.setVisible(running)
        self.send.setVisible(not running)
        self.input.setEnabled(not running)
        if running:
            self.answer.hide()
        self.adjustSize()

    def set_status(self, text: str) -> None:
        self.status.setText(text)

    def show_answer(self, text: str) -> None:
        self.answer.setText(text)
        self.answer.setVisible(bool(text))
        self.adjustSize()

    def ask(self, description: str) -> None:
        self.confirm_label.setText(f"Review: {description}")
        self.confirm_box.show()
        self.adjustSize()
        self.show()

    def set_recording(self, recording: bool) -> None:
        self.mic.setProperty("recording", "true" if recording else "false")
        self.mic.style().unpolish(self.mic)
        self.mic.style().polish(self.mic)
