"""Render the SVG logo to the PNG and ICO files the installers need.

    python scripts/make_icons.py
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "src" / "opensky" / "assets" / "logo.svg"
OUT = ROOT / "packaging"
SIZES = [16, 24, 32, 48, 64, 128, 256, 512]


def render(size: int) -> Image.Image:
    renderer = QSvgRenderer(str(SVG))
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p)
    p.end()
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(data))).convert("RGBA")


def main() -> int:
    QGuiApplication.instance() or QGuiApplication(sys.argv)
    OUT.mkdir(exist_ok=True)
    images = {s: render(s) for s in SIZES}
    images[512].save(OUT / "opensky.png")
    images[256].save(OUT / "opensky.ico", sizes=[(s, s) for s in SIZES if s <= 256])
    images[256].save(ROOT / "docs" / "assets" / "logo-256.png")
    print(f"wrote {OUT / 'opensky.ico'} and {OUT / 'opensky.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
