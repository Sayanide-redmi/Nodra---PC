"""Small vector icons and accessible controls used throughout the desktop UI."""
from PySide6.QtCore import Qt, QRect, QRectF, QSize, Property, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QBrush, QPen, QPalette, QCursor, QPainterPath
from PySide6.QtWidgets import QCheckBox, QSizePolicy, QLabel, QAbstractButton, QTreeWidget, QListWidget, QSpinBox

PATHS = {
    "dashboard": '<rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2"/>',
    "console": '<path d="m4 6 6 6-6 6M12 18h8"/>',
    "box": '<path d="m12 3 9 5v9l-9 5-9-5V8zM3 8l9 5 9-5M12 13v9"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18h2a2.5 2.5 0 0 0 1.5-4.5 1.7 1.7 0 0 1 1-3h2A3.5 3.5 0 0 0 22 10C21 6 17 3 12 3z"/><path d="M7 11h.1M10 7h.1M15 7h.1"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "file": '<path d="M6 3h8l5 5v13H6zM14 3v6h5"/>',
    "sliders": '<path d="M3 7h9m5 0h4M3 17h4m5 0h9"/><circle cx="14.5" cy="7" r="2.5"/><circle cx="9.5" cy="17" r="2.5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "server": '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.1M7 16.5h.1"/>',
    "database": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
    "download": '<path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"/>',
    "upload": '<path d="M12 16V4m-5 5 5-5 5 5M4 17v4h16v-4"/>',
    "refresh": '<path d="M20 7v5h-5M4 17v-5h5M5 10a8 8 0 0 1 14-4l1 6M4 12l1 6a8 8 0 0 0 14-4"/>',
    "play": '<path d="m8 4 12 8-12 8z"/>',
    "stop": '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    "force": '<path d="m13 2-9 12h7l-1 8 10-13h-7z"/>',
    "check": '<path d="m5 12 4 4L19 6"/>',
    "close": '<path d="m6 6 12 12M18 6 6 18"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.1"/>',
    "warning": '<path d="M12 3 2.8 20h18.4L12 3z"/><path d="M12 9v4M12 16h.1"/>',
    "copy": '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
}
from functools import lru_cache
from .theme import current_accent, map_color, theme_color

_icon_sources = {}


@lru_cache(maxsize=512)
def _make_icon(name, color, accent):
    body = PATHS.get(name, PATHS["file"])
    stroke = map_color(color, accent)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="{stroke}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    pix = QPixmap()
    pix.loadFromData(svg.encode(), "SVG")
    result = QIcon(pix)
    _icon_sources[result.cacheKey()] = (name, color)
    return result


def icon(name, color="#a99dc6"):
    return _make_icon(name, color, current_accent().name())


class ThemedSpinBox(QSpinBox):
    """Spin box with explicit vector step arrows instead of platform glyphs."""
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        from .theme import theme_color

        area = QRectF(self.width() - 25, 1, 24, max(0, self.height() - 2))
        if area.width() <= 0 or area.height() < 10:
            painter.end()
            return
        mouse = self.mapFromGlobal(QCursor.pos()) if self.underMouse() else None
        top = QRectF(area.left() + 1, area.top() + 1, area.width() - 2, (area.height() - 2) / 2)
        bottom = QRectF(top.left(), top.bottom(), top.width(), area.bottom() - top.bottom() - 1)
        surface = QColor(theme_color("#211e30"))
        hovered = QColor(theme_color("#39304b"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(surface)
        painter.drawRoundedRect(area, 5, 5)
        if mouse is not None and top.contains(mouse):
            painter.setBrush(hovered)
            painter.drawRoundedRect(top, 4, 4)
        elif mouse is not None and bottom.contains(mouse):
            painter.setBrush(hovered)
            painter.drawRoundedRect(bottom, 4, 4)
        painter.setPen(QPen(QColor(theme_color("#665a7d")), 0.8))
        painter.drawLine(area.left(), area.top() + 2, area.left(), area.bottom() - 2)
        painter.drawLine(top.left() + 2, top.bottom(), top.right() - 2, top.bottom())

        pen = QPen(QColor(theme_color("#ded2f4")), 1.35, Qt.PenStyle.SolidLine,
                   Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cx = area.center().x()
        cy_top = top.center().y()
        cy_bottom = bottom.center().y()
        up = QPainterPath()
        up.moveTo(cx - 3.2, cy_top + 1.4)
        up.lineTo(cx, cy_top - 1.8)
        up.lineTo(cx + 3.2, cy_top + 1.4)
        down = QPainterPath()
        down.moveTo(cx - 3.2, cy_bottom - 1.4)
        down.lineTo(cx, cy_bottom + 1.8)
        down.lineTo(cx + 3.2, cy_bottom - 1.4)
        painter.drawPath(up)
        painter.drawPath(down)
        painter.end()


class ThemedIconLabel(QLabel):
    def __init__(self, name, color="#a99dc6", size=22):
        super().__init__()
        self.source = (name, color, size)
        self.refresh()

    def refresh(self):
        name, color, size = self.source
        self.setPixmap(icon(name, color).pixmap(size, size))


def refresh_icons(app):
    """Refresh existing icons once per theme change. New icons use the current theme."""
    def updated(old):
        source = _icon_sources.get(old.cacheKey())
        return icon(*source) if source else None
    for widget in app.allWidgets():
        if isinstance(widget, ThemedIconLabel):
            widget.refresh()
        elif isinstance(widget, QAbstractButton):
            new = updated(widget.icon())
            if new is not None: widget.setIcon(new)
        elif isinstance(widget, QListWidget):
            for i in range(widget.count()):
                item = widget.item(i)
                new = updated(item.icon())
                if new is not None: item.setIcon(new)
        elif isinstance(widget, QTreeWidget):
            def visit(item):
                new = updated(item.icon(0))
                if new is not None: item.setIcon(0, new)
                for i in range(item.childCount()): visit(item.child(i))
            for i in range(widget.topLevelItemCount()): visit(widget.topLevelItem(i))


def paint_inset_checkbox(painter, rect, checked=False, focused=False):
    """Shared rounded checkbox mark for list delegates and standard controls."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    from .theme import current_accent, theme_color
    rect = QRectF(rect)
    accent = current_accent()
    if checked:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawRoundedRect(rect, 4, 4)
        inset = rect.adjusted(4, 4, -4, -4)
        painter.setBrush(QColor(theme_color("#211e30")))
        painter.drawRoundedRect(inset, 2, 2)
    else:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(theme_color("#766b8e")), 1.25))
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
    if focused:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(theme_color("#d0bcff")), 1))
        painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 6, 6)
    painter.restore()


class InsetCheckBox(QCheckBox):
    """Accessible QCheckBox with the app's rounded inset-square rendering."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(22)

    def sizeHint(self):
        label_width = self.fontMetrics().horizontalAdvance(self.text()) if self.text() else 0
        return QSize(26 + label_width, max(22, self.fontMetrics().height()))

    def paintEvent(self, event):
        painter = QPainter(self)
        indicator = QRectF(3, (self.height()-16)/2, 16, 16)
        paint_inset_checkbox(painter, indicator, self.isChecked(), self.hasFocus())
        if self.text():
            painter.setFont(self.font())
            painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
            painter.drawText(QRect(26, 0, max(0, self.width()-26), self.height()),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             self.text())
        painter.end()


class CompactCheckbox(InsetCheckBox):
    """Small icon-only checkbox used for selecting installed content."""
    def __init__(self, parent=None):
        super().__init__("", parent)
        self.setFixedSize(22, 22)
        self.setAccessibleName("Select item")


class Toggle(QCheckBox):
    """A switch with the same keyboard and accessibility behavior as a checkbox."""
    def __init__(self, checked=False, name=""):
        super().__init__()
        self.setAccessibleName(name)
        self.setChecked(checked)
        self.setFixedSize(42, 24)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._position = float(checked)
        self.anim = QPropertyAnimation(self, b"position", self)
        self.anim.setDuration(160)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.toggled.connect(self.animate)

    def get_position(self): return self._position
    def set_position(self, value):
        self._position = value
        self.update()
    position = Property(float, get_position, set_position)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def animate(self, checked):
        self.anim.stop()
        self.anim.setStartValue(self._position)
        self.anim.setEndValue(float(checked))
        self.anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        from .theme import current_accent
        a, b = QColor(theme_color("#454057")), current_accent()
        t = self._position
        color = QColor(*(round(x + (y-x)*t) for x,y in zip((a.red(),a.green(),a.blue()),(b.red(),b.green(),b.blue()))))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(1, 2, 40, 20), 10, 10)
        p.setBrush(QColor("#f5efff") if self.isEnabled() else QColor("#9993a6"))
        p.drawEllipse(QRectF(4 + 18*t, 5, 14, 14))
        if self.hasFocus():
            from PySide6.QtGui import QPen
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(theme_color("#d0bcff")), 1))
            p.drawRoundedRect(QRectF(0.5, 1.5, 41, 21), 10, 10)

