"""System tray icon: open the bar, settings, quit."""

from __future__ import annotations

from importlib import resources

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


def app_icon() -> QIcon:
    path = resources.files("opensky") / "assets" / "logo.svg"
    return QIcon(str(path))


def make_tray(parent, on_open, on_settings, on_quit) -> QSystemTrayIcon | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None
    tray = QSystemTrayIcon(app_icon(), parent)
    tray.setToolTip("OpenSky — Ctrl+Alt+Space")
    menu = QMenu()
    for label, fn in (("Open OpenSky", on_open), ("Settings…", on_settings), (None, None), ("Quit", on_quit)):
        if label is None:
            menu.addSeparator()
            continue
        action = QAction(label, menu)
        action.triggered.connect(fn)
        menu.addAction(action)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: on_open() if reason == QSystemTrayIcon.Trigger else None)
    tray._menu = menu  # keep a reference; Qt doesn't own it
    tray.show()
    return tray
