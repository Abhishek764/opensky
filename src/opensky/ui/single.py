"""Only one OpenSky per user: a second launch just brings up the running one."""

from __future__ import annotations

import getpass

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def _name() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return f"opensky-{user}"


def notify_running() -> bool:
    """If OpenSky is already running, ask it to show itself and return True."""
    sock = QLocalSocket()
    sock.connectToServer(_name())
    if not sock.waitForConnected(300):
        return False
    sock.write(b"show")
    sock.waitForBytesWritten(300)
    sock.disconnectFromServer()
    return True


class InstanceServer(QObject):
    show_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        QLocalServer.removeServer(_name())  # clean up after a crash
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._on_connection)
        self.server.listen(_name())

    def _on_connection(self) -> None:
        sock = self.server.nextPendingConnection()
        if sock is not None:
            sock.readyRead.connect(self.show_requested)
            sock.disconnected.connect(sock.deleteLater)
