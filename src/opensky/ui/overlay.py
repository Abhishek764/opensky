"""A transparent, click-through layer over the whole screen where OpenSky draws.

It shows where the agent clicks, points at things, circles regions, draws
arrows and shows captions. Coordinates come in as real screen pixels and are
converted to Qt's device-independent pixels here.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from opensky.ui.native import exclude_from_capture

ACCENT = "#ff3b6b"
PULSE_SECONDS = 0.6
POINTER_SECONDS = 6.0
CAPTION_SECONDS = 7.0
SECONDS_PER_CHARACTER = 0.08  # a long caption stays for as long as it takes to say


class Overlay(QWidget):
    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        screen = QGuiApplication.primaryScreen()
        self.setGeometry(screen.geometry())
        self.dpr = screen.devicePixelRatio()
        self.items: list[dict] = []
        self.caption: tuple[str, float] | None = None
        self.working = False
        self.caption_bg = QColor(12, 14, 28, 225)
        self.caption_fg = QColor("white")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        exclude_from_capture(self)

    # -- commands (main thread) --------------------------------------------

    def handle(self, name: str, args: tuple) -> None:
        getattr(self, name)(*args)
        if not self.isVisible():
            self.show()

    def pulse(self, x: int, y: int) -> None:
        self.items.append({"kind": "pulse", "p": self._p(x, y), "t": time.monotonic()})

    def point(self, x: int, y: int, label: str) -> None:
        self.items.append({"kind": "pointer", "p": self._p(x, y), "label": label, "t": time.monotonic()})

    def annotate(self, shape: str, geom: dict, text: str, color: str) -> None:
        item = {"kind": shape, "p": self._p(geom["x"], geom["y"]), "text": text, "color": color, "t": time.monotonic()}
        if "w" in geom or "h" in geom:
            item["w"] = geom.get("w", geom.get("h", 80)) / self.dpr
            item["h"] = geom.get("h", geom.get("w", 80)) / self.dpr
        if "x2" in geom:
            item["p2"] = self._p(geom["x2"], geom["y2"])
        self.items.append(item)

    def say(self, text: str) -> None:
        self.caption = (text, time.monotonic())

    def style(self, background: str | None, color: str | None) -> None:
        if background and QColor(background).isValid():
            bg = QColor(background)
            bg.setAlpha(235)
            self.caption_bg = bg
        if color and QColor(color).isValid():
            self.caption_fg = QColor(color)

    def clear(self) -> None:
        self.items.clear()
        self.caption = None

    def set_working(self, working: bool) -> None:
        self.working = working
        if working and not self.isVisible():
            self.show()

    # -- drawing -------------------------------------------------------------

    def _p(self, x: int, y: int) -> QPointF:
        g = self.geometry()
        return QPointF(x / self.dpr - g.x(), y / self.dpr - g.y())

    def _tick(self) -> None:
        now = time.monotonic()
        self.items = [
            i
            for i in self.items
            if not (i["kind"] == "pulse" and now - i["t"] > PULSE_SECONDS)
            and not (i["kind"] == "pointer" and now - i["t"] > POINTER_SECONDS)
        ]
        if self.caption and now - self.caption[1] > max(CAPTION_SECONDS, len(self.caption[0]) * SECONDS_PER_CHARACTER):
            self.caption = None
        if self.items or self.caption or self.working:
            self.update()
        elif self.isVisible():
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        now = time.monotonic()

        if self.working:  # thin glowing frame: the agent is in control
            pen = QPen(QColor(ACCENT))
            pen.setWidth(4)
            phase = (now * 1.5) % 2
            c = QColor(ACCENT)
            c.setAlphaF(0.35 + 0.35 * abs(1 - phase))
            pen.setColor(c)
            p.setPen(pen)
            p.drawRect(self.rect().adjusted(2, 2, -2, -2))

        for item in self.items:
            kind = item["kind"]
            color = QColor(item.get("color", ACCENT))
            if kind == "pulse":
                age = (now - item["t"]) / PULSE_SECONDS
                c = QColor(ACCENT)
                c.setAlphaF(max(0.0, 1 - age))
                p.setPen(QPen(c, 3))
                p.setBrush(Qt.NoBrush)
                r = 8 + 28 * age
                p.drawEllipse(item["p"], r, r)
            elif kind == "pointer":
                self._pointer(p, item["p"], item["label"], now - item["t"])
            elif kind == "circle":
                p.setPen(QPen(color, 4))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(item["p"], item.get("w", 80) / 2, item.get("h", 80) / 2)
                self._label(p, item["p"] + QPointF(0, item.get("h", 80) / 2 + 18), item["text"], color)
            elif kind == "box":
                p.setPen(QPen(color, 4))
                p.setBrush(Qt.NoBrush)
                w, h = item.get("w", 120), item.get("h", 60)
                p.drawRoundedRect(QRectF(item["p"].x() - w / 2, item["p"].y() - h / 2, w, h), 8, 8)
                self._label(p, item["p"] + QPointF(0, h / 2 + 18), item["text"], color)
            elif kind == "arrow":
                self._arrow(p, item["p"], item.get("p2", item["p"] + QPointF(80, 0)), color)
                self._label(p, item["p"] - QPointF(0, 16), item["text"], color)
            elif kind == "text":
                self._label(p, item["p"], item["text"], color)

        if self.caption:
            self._caption(p, self.caption[0])
        p.end()

    def _label(self, p: QPainter, at: QPointF, text: str, color: QColor) -> None:
        if not text:
            return
        p.setFont(QFont("Segoe UI", 12, QFont.DemiBold))
        fm = p.fontMetrics()
        w, h = fm.horizontalAdvance(text) + 18, fm.height() + 10
        rect = QRectF(at.x() - w / 2, at.y() - h / 2, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(rect, h / 2, h / 2)
        p.setPen(QColor("white"))
        p.drawText(rect, Qt.AlignCenter, text)

    def _pointer(self, p: QPainter, at: QPointF, label: str, age: float) -> None:
        bob = 6 * abs(((age * 2) % 2) - 1)
        tip = at + QPointF(0, -bob)
        path = QPainterPath(tip)
        path.lineTo(tip + QPointF(-10, -26))
        path.lineTo(tip + QPointF(10, -26))
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawPath(path)
        ring = QColor(ACCENT)
        ring.setAlphaF(0.5)
        p.setPen(QPen(ring, 3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(at, 18, 18)
        self._label(p, tip + QPointF(0, -46), label, QColor(ACCENT))

    def _arrow(self, p: QPainter, a: QPointF, b: QPointF, color: QColor) -> None:
        p.setPen(QPen(color, 5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(a, b)
        d = b - a
        length = max((d.x() ** 2 + d.y() ** 2) ** 0.5, 1)
        ux, uy = d.x() / length, d.y() / length
        left = b - QPointF(ux * 18 - uy * 10, uy * 18 + ux * 10)
        right = b - QPointF(ux * 18 + uy * 10, uy * 18 - ux * 10)
        head = QPainterPath(b)
        head.lineTo(left)
        head.lineTo(right)
        head.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPath(head)

    def _caption(self, p: QPainter, text: str) -> None:
        p.setFont(QFont("Segoe UI", 15, QFont.DemiBold))
        fm = p.fontMetrics()
        max_w = min(self.width() - 80, 900)
        rect = fm.boundingRect(0, 0, max_w, 400, Qt.TextWordWrap, text)
        w, h = rect.width() + 40, rect.height() + 24
        box = QRectF((self.width() - w) / 2, self.height() - h - 70, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(self.caption_bg)
        p.drawRoundedRect(box, 16, 16)
        p.setPen(self.caption_fg)
        p.drawText(box.adjusted(20, 12, -20, -12), Qt.TextWordWrap | Qt.AlignCenter, text)
