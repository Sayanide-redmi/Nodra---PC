"""Bundled, locally loaded interface and monospace fonts."""
from pathlib import Path
from PySide6.QtGui import QFont, QFontDatabase


def mono_font_family():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    return (app.property("monoFontFamily") if app else None) or "Consolas"


def load_fonts(app):
    folder = Path(__file__).with_name("fonts")
    families = set()
    for file in folder.glob("*.ttf"):
        font_id = QFontDatabase.addApplicationFont(str(file))
        if font_id >= 0:
            families.update(QFontDatabase.applicationFontFamilies(font_id))
    ui_family = "Inter" if "Inter" in families else "Segoe UI"
    app.setProperty("uiFontFamily", ui_family)
    app.setProperty("monoFontFamily", "IBM Plex Mono" if "IBM Plex Mono" in families else "Consolas")
    font = QFont(ui_family, 10)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)
