"""Shared application branding."""
from pathlib import Path
from PySide6.QtGui import QIcon, QPixmap

APP_NAME = "Nodra"


def app_icon(primary=None, secondary=None):
    source = Path(__file__).with_name("nodra.svg")
    if not primary:
        return QIcon(str(source))
    markup = source.read_text(encoding="utf-8")
    markup = markup.replace("#a991ff", primary).replace("#5d4dbd", secondary or primary)
    pixmap = QPixmap()
    pixmap.loadFromData(markup.encode("utf-8"), "SVG")
    return QIcon(pixmap)
