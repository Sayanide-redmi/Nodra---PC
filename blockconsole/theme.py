"""Visual styling and animated status indicator."""
from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget

STYLE = """
QWidget { color: #e9e6f8; font-family: 'Inter', 'Segoe UI'; font-size: 10pt; }
QMainWindow, QWidget#root { background: #151323; }
QFrame#panel, QGroupBox { background: qlineargradient(x1:0,y1:0,x2:0.8,y2:1,
 stop:0 #302a46, stop:0.48 #242039, stop:1 #201c32); border: 1px solid #51486c; border-radius: 18px; }
QGroupBox { margin-top: 16px; padding: 15px 10px 10px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 5px; color: #c3aafc; }
QLabel#brand { font-size: 25pt; font-weight: 700; color: #f4edff; }
QLabel#title { font-size: 17pt; font-weight: 600; color: #f0e9ff; }
QLabel#muted { color: #b2a9c9; }
QLabel#section { color: #c5aaff; font-weight: 600; }
QPushButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #423958,stop:1 #302940);
 border: 1px solid #625579; border-radius: 12px; padding: 8px 15px; color: #eee8ff; }
QPushButton:hover { background: #51436c; border-color: #ba9bf4; }
QPushButton:pressed { background: #302640; }
QPushButton:disabled { color: #79728e; background: #29243a; border-color: #39334d; }
QPushButton#primary { color: #211733; font-weight: 650; border-color: #d3bcff;
 background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #dbc5ff,stop:0.42 #b794f5,stop:1 #9973e3); }
QPushButton#primary:hover { background: #d1b8ff; }
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QListWidget, QTableWidget {
 background: #171526; color: #eee9ff; border: 1px solid #4b4166; border-radius: 11px;
 padding: 7px; selection-background-color: #70549e; selection-color: white; }
QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #b89bf6; }
QComboBox::drop-down { border: 0; width: 24px; }
QComboBox QAbstractItemView { background: #242039; color: #eee9ff; selection-background-color: #604a87; }
QListWidget::item { padding: 8px; border-radius: 8px; }
QListWidget::item:selected { background: #594576; color: #fff1ff; }
QTabWidget::pane { border: 1px solid #4c4264; border-radius: 16px; background: #211d34; }
QTabBar::tab { background: #2a253e; color: #bdb1d2; border: 1px solid #4b405f;
 border-radius: 11px; padding: 9px 15px; margin: 2px 4px 5px 0; }
QTabBar::tab:selected { color: #241636; background: #c3a6ff; border-color: #ddcaff; }
QTabBar::tab:hover:!selected { background: #443653; color: #f5eaff; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 17px; height: 17px; background: #191627; border: 1px solid #6c5b87; border-radius: 5px; }
QCheckBox::indicator:checked { background: #bb9cf5; border: 2px solid #e0caff; }
QScrollBar:vertical { background: #211b31; width: 10px; border-radius: 5px; }
QScrollBar::handle:vertical { background: #665579; min-height: 24px; border-radius: 5px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: #211b31; height: 10px; border-radius: 5px; }
QScrollBar::handle:horizontal { background: #665579; min-width: 24px; border-radius: 5px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

QDialog, QMessageBox { background: #252039; }
QWizard, QWizardPage { background: #252039; }
QWidget#solidPage, QWidget#pageViewport, QScrollArea#pageScroll,
QWidget#cardContainer, QWidget#cardViewport, QScrollArea#cardScroll,
QStackedWidget { background: #211d34; }
QFrame#contentCard { background: #29233c; border: 1px solid #514568; border-radius: 15px; }
QFrame#contentCard:hover { border-color: #a98be2; background: #302743; }
QFrame#contentCard[selected="true"] { border: 2px solid #c3a6ff; background: #342a49; }
QLabel#cardTitle { font-size: 12pt; font-weight: 700; color: #f3eaff; }
QLabel#cardDesc { color: #c2b8d3; }
"""

STYLE += """
QMainWindow, QWidget#root { background: #171622; }
QFrame#sidebar { background: #1d1b2b; border: 0; border-radius: 16px; }
QFrame#workspace { background: #211e30; border: 0; border-radius: 16px; }
QLabel#brand { font-size: 17pt; color: #f1ebff; font-weight: 700; }
QLabel#section { color: #bba6e9; font-weight: 600; }
QLabel#muted { color: #a9a2bc; }
QPushButton { background: #302a41; border: 1px solid #393249; border-radius: 9px;
 padding: 7px 12px; color: #e7def5; }
QPushButton:hover { background: #3b3250; border-color: #514363; }
QPushButton#primary { background: #b89af6; color: #211631; border: 1px solid #c3aafa; }
QPushButton#primary:hover { background: #c8afff; }
QPushButton:disabled { background: #292536; color: #777087; border-color: #302b3d; }
QPushButton#navButton, QPushButton#cardHeading { text-align: left; background: transparent;
 border: 0; padding: 10px; border-radius: 9px; }
QPushButton#navButton:hover, QPushButton#cardHeading:hover { background: #302a41; }
QPushButton#navButton:checked { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
 stop:0 rgba(185,154,250,0), stop:0.25 rgba(185,154,250,36),
 stop:0.5 rgba(185,154,250,128), stop:0.75 rgba(185,154,250,190),
 stop:1 rgba(185,154,250,255)); color: #eee4ff; }
QPushButton#cardHeading { font-size: 12pt; font-weight: 600; }
QFrame#dashboardCard { background: #292438; border: 1px solid #302a40; border-radius: 13px; }
QFrame#dashboardCard:hover { background: #2d273e; border-color: #56476e; }
QFrame#dashboardCard[selected="true"] { background: #302841; border-color: #544466; }
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QListWidget, QTableWidget {
 background: #1b1929; color: #eee8fa; border: 1px solid #39324a; border-radius: 8px;
 selection-background-color: #604a85; selection-color: #ffffff; }
QWidget#solidPage, QWidget#pageViewport, QScrollArea#pageScroll, QStackedWidget,
QWidget#cardContainer, QWidget#cardViewport, QScrollArea#cardScroll { background: #211e30; }
QDialog, QMessageBox, QWizard, QWizardPage { background: #252137; }
QScrollArea, QScrollArea > QWidget > QWidget { background: #211e30; border: 0; }
QTreeWidget { background: #1b1929; color: #e6def3; border: 1px solid #39324a; border-radius: 8px; }
QTreeWidget::item { padding: 5px 2px; }
QTreeWidget::item:selected { background: #403354; }
QListWidget::item { border-bottom: 1px solid #302a3f; border-radius: 0; }
QFrame#divider { color: #393347; background: #393347; max-height: 1px; border: 0; }
QHeaderView::section { background: #2a2639; color: #bcb2ce; border: 0; padding: 7px; }
QTabWidget::pane { border: 0; background: #211e30; }
QTabBar::tab { background: #292438; border: 0; border-radius: 8px; padding: 8px 13px; }
QTabBar::tab:selected { background: #403354; color: #e7d7ff; }
QComboBox QAbstractItemView { background: #282236; color: #eee8fa;
 border: 1px solid #49405c; border-radius: 10px; padding: 4px;
 selection-background-color: #49395f; outline: 0; }
QComboBox QAbstractItemView::item { padding: 6px 10px; min-height: 20px; border-radius: 6px; }
QFrame#projectOverlay { background: #292438; border: 1px solid #514563; border-radius: 16px; }
QFrame#detailAside { background: #302a40; border: 0; border-radius: 10px; }
QFrame#toast { background: #39304b; border: 1px solid #66547e; border-radius: 12px; }
QFrame#toastSuccess { background: #183c30; border: 1px solid #2f9d68; border-radius: 12px; }
QFrame#toastError { background: #43272e; border: 1px solid #a94b5a; border-radius: 12px; }
QFrame#toastInfo { background: #302840; border: 1px solid #66547e; border-radius: 12px; }
QPushButton#toastClose { background: transparent; border: 0; border-radius: 12px; padding: 2px; min-width: 22px; min-height: 22px; }
QPushButton#toastClose:hover { background: rgba(255,255,255,24); }
QFrame#sidebarDock { background: rgba(20,18,30,30); border-radius: 12px; }
QFrame#sidebarDock QPushButton#navButton:hover { background: rgba(185,154,250,28); }
QFrame#sidebarDock QPushButton#navButton:checked { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
 stop:0 rgba(185,154,250,0), stop:0.25 rgba(185,154,250,36),
 stop:0.5 rgba(185,154,250,128), stop:0.75 rgba(185,154,250,190),
 stop:1 rgba(185,154,250,255)); }
"""

from pathlib import Path
_chevron = (Path(__file__).resolve().parent / "chevron.svg").as_posix()
STYLE += f"""
QComboBox::down-arrow {{ image: url("{_chevron}"); width: 14px; height: 14px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right;
 width: 24px; border: 0; border-top-right-radius: 8px; border-bottom-right-radius: 8px; }}
QProgressBar {{ background: #30283f; border: 0; border-radius: 2px; }}
QProgressBar::chunk {{ background: #b89af6; border-radius: 2px; }}
QListWidget#versionList::item:selected {{ background: #332b43; }}
"""


STYLE += """
QPushButton#navButton, QPushButton#navButton:hover {
 background: transparent; border: 0; }
QPushButton#navButton:checked, QPushButton#navButton:hover:checked { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
 stop:0 rgba(185,154,250,0), stop:1 rgba(185,154,250,0)); color: #eee4ff; }
QFrame#sidebarDock QPushButton#navButton:hover:checked { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
 stop:0 rgba(185,154,250,0), stop:1 rgba(185,154,250,0)); }
"""

from functools import lru_cache
import colorsys
import re
import tempfile

DEFAULT_ACCENT = "#b99afa"
_arrow_dir = tempfile.TemporaryDirectory(prefix="blockconsole-theme-")


@lru_cache(maxsize=8192)
def map_color(value, accent):
    """Shift violet UI surfaces and accents together, preserving semantic colors."""
    if accent.lower() == DEFAULT_ACCENT: return value
    chosen = QColor(accent)
    original = QColor(value)
    if not chosen.isValid() or not original.isValid(): return value
    h, sat, val = colorsys.rgb_to_hsv(original.redF(), original.greenF(), original.blueF())
    if not 0.64 <= h <= 0.86 or sat < 0.025: return value
    nh, ns, _ = colorsys.rgb_to_hsv(chosen.redF(), chosen.greenF(), chosen.blueF())
    dh, _, _ = colorsys.rgb_to_hsv(*[int(DEFAULT_ACCENT[i:i+2], 16)/255 for i in (1, 3, 5)])
    rgb = colorsys.hsv_to_rgb((h + nh - dh) % 1, min(1, sat * min(1.25, ns / 0.60)), val)
    return "#" + "".join(f"{round(c*255):02x}" for c in rgb)


def current_accent():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    return QColor((app.property("accentColor") if app else None) or DEFAULT_ACCENT)


def current_theme_style():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    return (app.property("accentStyle") if app else None) or "solid"


def current_secondary_accent():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    primary = current_accent()
    if current_theme_style() == "duo" and app:
        secondary = QColor(app.property("accentSecondaryColor") or "")
        if secondary.isValid():
            return secondary
    return primary.lighter(132)


def theme_color(value):
    return map_color(value, current_accent().name())


@lru_cache(maxsize=64)
def accent_style(accent):
    if not QColor(accent).isValid(): return STYLE
    style = re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: map_color(m.group(), accent), STYLE)
    chosen = QColor(accent)
    def recolor_rgba(match):
        r, g, b, alpha = (int(match.group(i)) for i in range(1, 5))
        if (r, g, b) == (185, 154, 250):
            r, g, b = chosen.red(), chosen.green(), chosen.blue()
        return f"rgba({r},{g},{b},{alpha})"
    style = re.sub(r"rgba\((\d+),(\d+),(\d+),(\d+)\)", recolor_rgba, style)
    arrow = Path(_arrow_dir.name) / (QColor(accent).name()[1:] + ".svg")
    if not arrow.exists():
        color = map_color("#c6b5e0", accent)
        arrow.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="m4 6 4 4 4-4" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
    return style.replace(_chevron, arrow.as_posix())


def set_theme_sheet(widget, sheet):
    widget._theme_sheet = sheet
    widget.setStyleSheet(re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: theme_color(m.group()), sheet))


def apply_theme(accent, secondary=None, style="solid"):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QPalette
    app = QApplication.instance()
    color = QColor(accent)
    if not app or not color.isValid(): return
    secondary_color = QColor(secondary or color.name())
    if not secondary_color.isValid():
        secondary_color = QColor(color)
    style = "duo" if style == "duo" else "solid"
    unchanged = (app.property("accentColor") == color.name()
                 and app.property("accentSecondaryColor") == secondary_color.name()
                 and app.property("accentStyle") == style)
    if unchanged:
        return
    app.setProperty("accentColor", color.name())
    app.setProperty("accentSecondaryColor", secondary_color.name())
    app.setProperty("accentStyle", style)
    palette = app.palette()
    for role, value in ((QPalette.ColorRole.Window, "#252039"),
                        (QPalette.ColorRole.Base, "#171526"),
                        (QPalette.ColorRole.AlternateBase, "#242039"),
                        (QPalette.ColorRole.Button, "#302940"),
                        (QPalette.ColorRole.WindowText, "#e9e6f8"),
                        (QPalette.ColorRole.Text, "#eee9ff"),
                        (QPalette.ColorRole.ButtonText, "#eee8ff")):
        palette.setColor(role, QColor(map_color(value, color.name())))
    palette.setColor(QPalette.ColorRole.Highlight, color)
    palette.setColor(QPalette.ColorRole.Link, color)
    app.setPalette(palette)
    app.setStyleSheet(accent_style(color.name()))
    from .branding import app_icon
    themed_icon = app_icon(color.name(), current_secondary_accent().name())
    app.setWindowIcon(themed_icon)
    from .widgets import refresh_icons
    refresh_icons(app)
    for widget in app.allWidgets():
        if hasattr(widget, "_theme_sheet"):
            set_theme_sheet(widget, widget._theme_sheet)
        if hasattr(widget, "refresh_theme"):
            widget.refresh_theme()
        lifecycle = getattr(widget, "lifecycle", None)
        if lifecycle and hasattr(lifecycle, "tray"):
            lifecycle.tray.setIcon(themed_icon)
    for widget in app.topLevelWidgets():
        widget.setWindowIcon(themed_icon)
        widget.update()


class Pulse(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(22, 22)
        self._state = "Stopped"
        self.color = QColor("#b6a4d5")
        self._phase = 0.0
        self.animation = QPropertyAnimation(self, b"phase", self)
        self.animation.setDuration(1400)
        self.animation.setKeyValueAt(0.0, 0.0)
        self.animation.setKeyValueAt(0.5, 1.0)
        self.animation.setKeyValueAt(1.0, 0.0)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.animation.setLoopCount(-1)

    def get_phase(self):
        return self._phase

    def set_phase(self, value):
        self._phase = value
        self.update()

    phase = Property(float, get_phase, set_phase)

    def set_state(self, state):
        colors = {"Running": "#78e5c5", "Starting": "#efbc78", "Stopping": "#efbc78"}
        self._state = state
        self.color = QColor(colors.get(state, theme_color("#9c8eb6")))
        if state in ("Starting", "Stopping"):
            if self.animation.state() != QPropertyAnimation.State.Running:
                self.animation.start()
        else:
            self.animation.stop()
            self._phase = 0.35
        self.update()

    def paintEvent(self, event):
        if self._state not in ("Running", "Starting", "Stopping"):
            self.color = QColor(theme_color("#9c8eb6"))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.color)
        c.setAlpha(int(50 + 70 * self._phase))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QRectF(1, 1, 20, 20))
        g = QRadialGradient(9, 8, 8)
        g.setColorAt(0, QColor("#ffffff"))
        g.setColorAt(0.5, self.color)
        g.setColorAt(1, self.color.darker(140))
        p.setBrush(g)
        p.drawEllipse(QRectF(6, 6, 10, 10))


from PySide6.QtWidgets import QPushButton
from PySide6.QtGui import QPen


class GlowButton(QPushButton):
    def __init__(self, text):
        super().__init__(text)
        self._glow = 0.0
        self.fade = QPropertyAnimation(self, b"glow", self)
        self.fade.setDuration(160)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)

    def get_glow(self):
        return self._glow

    def set_glow(self, value):
        self._glow = value
        self.update()

    glow = Property(float, get_glow, set_glow)

    def transition(self, target):
        self.fade.stop()
        self.fade.setStartValue(self._glow)
        self.fade.setEndValue(target)
        self.fade.start()

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.isEnabled(): self.transition(1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.transition(0.0)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._glow <= 0: return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = current_accent().lighter(115)
        color.setAlpha(int(150 * self._glow))
        painter.setPen(QPen(color, 1.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 11, 11)
        painter.end()

