"""Grab OpenSky's real widgets as PNGs for the website and docs.

Renders the actual command bar and settings dialog off-screen (no desktop, no
personal data) at 2x, and writes the positions of the parts the site points
at to a JSON file next to them.

    python scripts/capture_ui.py site/public/captures
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_SCALE_FACTOR", "2")
os.environ["OPENSKY_HOME"] = tempfile.mkdtemp(prefix="opensky-capture-")

from PySide6.QtWidgets import QApplication, QDialogButtonBox, QPushButton  # noqa: E402

from opensky.config import Config  # noqa: E402
from opensky.ui.bar import CommandBar  # noqa: E402
from opensky.ui.settings import SettingsDialog  # noqa: E402


def save(widget, out: Path, name: str) -> dict:
    widget.adjustSize()
    widget.show()
    QApplication.processEvents()
    pix = widget.grab()
    pix.save(str(out / f"{name}.png"))
    dpr = pix.devicePixelRatio()
    return {"width": round(pix.width() / dpr), "height": round(pix.height() / dpr)}


def rect_in(widget, child) -> dict:
    top_left = child.mapTo(widget, child.rect().topLeft())
    return {"x": top_left.x(), "y": top_left.y(), "w": child.width(), "h": child.height()}


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "captures")
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)
    meta: dict = {}

    bar = CommandBar(voice_enabled=True)
    bar.input.setText("Where do I paste my API key?")
    bar.set_status("Ready")
    meta["bar-ask"] = save(bar, out, "bar-ask")

    bar.input.clear()
    bar.set_running(True)
    bar.set_status("→ click(x=742, y=388) — open the compose window")
    meta["bar-running"] = save(bar, out, "bar-running")

    bar.ask("click(x=1012, y=640) — send the email to the team")
    bar.set_status("Waiting for you")
    meta["bar-review"] = save(bar, out, "bar-review")
    bar.hide()

    done = CommandBar(voice_enabled=True)
    done.set_status("Ready")
    done.show_answer("Done. Wi-Fi settings are open and you're connected to Home-5G.")
    meta["bar-done"] = save(done, out, "bar-done")
    done.hide()

    sorted_bar = CommandBar(voice_enabled=True)
    sorted_bar.set_status("Ready")
    sorted_bar.show_answer("Done. 214 files moved into Documents, Images, Installers and Archives.")
    meta["bar-sorted"] = save(sorted_bar, out, "bar-sorted")
    sorted_bar.hide()

    dialog = SettingsDialog(Config(provider="openai"))
    dialog.setMinimumWidth(520)
    meta["settings"] = save(dialog, out, "settings")
    meta["settings"]["key"] = rect_in(dialog, dialog.key)
    buttons = dialog.findChild(QDialogButtonBox)
    meta["settings"]["save"] = rect_in(dialog, buttons.button(QDialogButtonBox.Save))
    fetch = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Fetch models")
    meta["settings"]["fetch"] = rect_in(dialog, fetch)
    dialog.hide()

    (out / "captures.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
