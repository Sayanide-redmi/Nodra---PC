"""Frameless window chrome with a softly animated, transparent edge glow."""
import math
import time
from PySide6.QtCore import Qt, QEvent, QTimer, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QConicalGradient, QRegion
from PySide6.QtWidgets import QWidget, QToolButton, QLabel, QHBoxLayout, QVBoxLayout
from .theme import current_accent, current_secondary_accent, theme_color
from .widgets import ThemedIconLabel
from .branding import APP_NAME, app_icon

GLOW_MARGIN = 11
RADIUS = 19
# Exactly two separated hairline strokes with one broad ripple per edge.
# Kept at 40% of the previous width so the waves remain visibly distinct.
EDGE_WAVE_WIDTH = 0.248
EDGE_WAVE_GLOW_WIDTH = 2.4
EDGE_WAVES = (
    # Opposing phase motion and overlapping amplitude make the two ripples cross.
    (1.5, 2.175, 0.96, 0.0, 1.55),
    (4.8, 1.725, 0.78, math.pi, -1.55),
)


def rounded_path(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def wavy_rounded_path(rect, radius, phase, amplitude):
    """Smooth cubic ripples along the straight edges, joined by rounded corners."""
    path = QPainterPath()
    left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
    r = min(radius, rect.width()/2, rect.height()/2)
    k = 0.55228475
    path.moveTo(left+r, top)

    def edge(x, y, dx, dy, nx, ny):
        length = math.hypot(dx, dy)
        cycles = 1
        steps = cycles * 4 + 2
        omega = 2 * math.pi * cycles

        def point(t):
            envelope = math.sin(math.pi*t) ** 2
            wave = amplitude * math.sin(omega*t-phase) * envelope
            slope = amplitude * (omega*math.cos(omega*t-phase)*envelope +
                math.sin(omega*t-phase)*math.pi*math.sin(2*math.pi*t))
            return (x+dx*t+nx*wave, y+dy*t+ny*wave, dx+nx*slope, dy+ny*slope)

        for i in range(steps):
            t0, t1 = i/steps, (i+1)/steps
            x0, y0, vx0, vy0 = point(t0)
            x1, y1, vx1, vy1 = point(t1)
            d = (t1-t0)/3
            path.cubicTo(x0+vx0*d, y0+vy0*d, x1-vx1*d, y1-vy1*d, x1, y1)

    edge(left+r, top, right-left-2*r, 0, 0, -1)
    path.cubicTo(right-r+k*r, top, right, top+r-k*r, right, top+r)
    edge(right, top+r, 0, bottom-top-2*r, 1, 0)
    path.cubicTo(right, bottom-r+k*r, right-r+k*r, bottom, right-r, bottom)
    edge(right-r, bottom, -(right-left-2*r), 0, 0, 1)
    path.cubicTo(left+r-k*r, bottom, left, bottom-r+k*r, left, bottom-r)
    edge(left, bottom-r, 0, -(bottom-top-2*r), -1, 0)
    path.cubicTo(left, top+r-k*r, left+r-k*r, top, left+r, top)
    path.closeSubpath()
    return path


class ChromeButton(QToolButton):
    def __init__(self, window, action):
        super().__init__()
        self.owner, self.action = window, action
        self.setFixedSize(42, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName({"restart":"Restart Nodra", "min":"Minimize",
                                "max":"Maximize", "close":"Close"}[action])
        self.setToolTip(self.accessibleName())
        self.clicked.connect(self.perform)

    def perform(self):
        if self.action == "restart":
            lifecycle = getattr(self.owner, "lifecycle", None)
            if lifecycle:
                lifecycle.restart()
        elif self.action == "min": self.owner.showMinimized()
        elif self.action == "close": self.owner.close()
        elif self.action == "max": self.owner.toggle_maximize()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse() or self.isDown():
            color = QColor("#db5868") if self.action == "close" else current_accent()
            color.setAlpha(110 if self.isDown() else 65)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 7, 7)
        p.translate(self.width()/2, self.height()/2)
        p.setPen(QPen(QColor(theme_color("#eee8fa")), 1.3, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.action == "restart":
            p.drawArc(QRectF(-5, -5, 10, 10), 35 * 16, 285 * 16)
            p.drawLine(3, -5, 5, -5)
            p.drawLine(5, -5, 5, -3)
        elif self.action == "min": p.drawLine(-5, 3, 5, 3)
        elif self.action == "close":
            p.drawLine(-4, -4, 4, 4)
            p.drawLine(-4, 4, 4, -4)
        elif self.owner.is_chrome_maximized():
            p.drawRoundedRect(QRectF(-2, -5, 7, 7), 1.5, 1.5)
            p.setBrush(QColor(theme_color("#191724")))
            p.drawRoundedRect(QRectF(-5, -2, 7, 7), 1.5, 1.5)
        else:
            # Four rounded corners indicate expansion.
            for x, y in ((-5, -5), (5, -5), (5, 5), (-5, 5)):
                sx, sy = (1 if x < 0 else -1), (1 if y < 0 else -1)
                corner = QPainterPath(QPointF(x, y + sy * 3))
                corner.lineTo(x, y + sy)
                corner.quadTo(x, y, x + sx, y)
                corner.lineTo(x + sx * 3, y)
                p.drawPath(corner)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()


class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.owner = window
        self.setFixedHeight(44)
        row = QHBoxLayout(self)
        row.setContentsMargins(15, 4, 9, 3)
        row.setSpacing(5)
        from PySide6.QtWidgets import QLabel
        self.logo = QLabel()
        self.logo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.refresh_theme()
        row.addWidget(self.logo)
        title = QLabel(APP_NAME, objectName="cardTitle")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(title)
        row.addStretch()
        self.controls = [ChromeButton(window, action) for action in ("restart", "min", "max", "close")]
        for control in self.controls: row.addWidget(control)

    def refresh_theme(self):
        self.logo.setPixmap(app_icon(current_accent().name(), current_secondary_accent().name()).pixmap(25, 25))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.owner.windowHandle()
            if handle: handle.startSystemMove()
            event.accept()
        else: super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.controls[2].perform()
            event.accept()
        else: super().mouseDoubleClickEvent(event)


class ChromeSurface(QWidget):
    def __init__(self, window, content):
        super().__init__()
        self.owner = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 0, 1, 1)
        layout.setSpacing(0)
        self.title = TitleBar(window)
        layout.addWidget(self.title)
        layout.addWidget(content, 1)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = 0 if self.owner.is_chrome_maximized() else RADIUS
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setBrush(QColor(theme_color("#191724")))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(rounded_path(rect, radius))


class ChromeShell(QWidget):
    """Only the narrow outside margin is repainted during the glow animation."""
    def __init__(self, window, content):
        super().__init__()
        self.owner = window
        self.content = content
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.outer_layout = QVBoxLayout(self)
        self.outer_layout.setContentsMargins(GLOW_MARGIN, GLOW_MARGIN, GLOW_MARGIN, GLOW_MARGIN)
        self.outer_layout.setSpacing(0)
        self.surface = ChromeSurface(window, content)
        self.surface.setCursor(Qt.CursorShape.ArrowCursor)
        self.surface.installEventFilter(self)
        self.outer_layout.addWidget(self.surface)
        self.clock = QTimer(self)
        self.clock.setInterval(90)
        self.clock.timeout.connect(self.update_glow)
        self.epoch = time.monotonic()
        window.installEventFilter(self)

    def update_glow(self):
        if not self.isVisible() or self.owner.is_chrome_maximized() or self.owner.isMinimized():
            self.clock.stop()
            return
        if not self.owner.isActiveWindow(): return
        region = QRegion(self.rect()).subtracted(QRegion(self.surface.geometry().adjusted(1, 1, -1, -1)))
        self.update(region)

    def sync_state(self):
        ambient = getattr(self, "content", None)
        if hasattr(ambient, "set_paused"):
            ambient.set_paused(self.owner.isMinimized() or not self.owner.isActiveWindow() or not self.isVisible())
        flat = self.owner.is_chrome_maximized() or self.owner.isFullScreen()
        margin = 0 if flat else GLOW_MARGIN
        self.outer_layout.setContentsMargins(margin, margin, margin, margin)
        self.surface.title.controls[2].setAccessibleName("Restore" if flat else "Maximize")
        self.surface.title.controls[2].setToolTip(self.surface.title.controls[2].accessibleName())
        self.surface.title.controls[2].update()
        self.surface.update()
        if flat or self.owner.isMinimized(): self.clock.stop()
        elif self.isVisible() and not self.clock.isActive(): self.clock.start()
        self.update()

    def eventFilter(self, obj, event):
        if obj is self.surface and event.type() == QEvent.Type.Enter:
            self.unsetCursor()
        if obj is self.owner and event.type() == QEvent.Type.WindowStateChange:
            from .crash_reporting import record_event
            record_event("WINDOW STATE CHANGE", f"old={event.oldState()} new={self.owner.windowState()}")
            QTimer.singleShot(0, self.sync_state)
        elif obj is self.owner and event.type() in (QEvent.Type.WindowActivate, QEvent.Type.WindowDeactivate):
            QTimer.singleShot(0, self.sync_state)
        return False

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_state()

    def hideEvent(self, event):
        self.clock.stop()
        ambient = getattr(self, "content", None)
        if hasattr(ambient, "set_paused"):
            ambient.set_paused(True)
        super().hideEvent(event)

    def paintEvent(self, event):
        if self.owner.is_chrome_maximized() or self.owner.isFullScreen():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.surface.geometry())
        if rect.width() <= RADIUS * 2 or rect.height() <= RADIUS * 2:
            p.end()
            return
        elapsed = time.monotonic() - self.epoch
        accent = current_accent()
        p.setBrush(Qt.BrushStyle.NoBrush)
        for offset, amplitude, opacity, shift, speed in EDGE_WAVES:
            gradient = QConicalGradient(rect.center(), elapsed * 13 + shift * 9)
            glow_gradient = QConicalGradient(rect.center(), elapsed * 13 + shift * 9)
            for stop, shade, level in ((0, accent, 1), (.25, accent.lighter(125), .72),
                                       (.5, accent.darker(125), .94), (.75, accent.lighter(110), .65),
                                       (1, accent, 1)):
                color = QColor(shade)
                color.setAlpha(round(255 * opacity * level))
                gradient.setColorAt(stop, color)
                glow_color = QColor(shade)
                glow_color.setAlpha(round(255 * opacity * level * 0.25))
                glow_gradient.setColorAt(stop, glow_color)
            shape = rect.adjusted(-offset, -offset, offset, offset)
            phase = elapsed * speed + shift
            wave = wavy_rounded_path(shape, RADIUS+offset, phase, amplitude)
            p.setPen(QPen(glow_gradient, EDGE_WAVE_GLOW_WIDTH))
            p.drawPath(wave)
            p.setPen(QPen(gradient, EDGE_WAVE_WIDTH))
            p.drawPath(wave)

    def edges_at(self, pos):
        if self.owner.is_chrome_maximized() or self.owner.isFullScreen(): return Qt.Edge(0)
        edges = Qt.Edge(0)
        band = GLOW_MARGIN + 1
        if pos.x() < band: edges |= Qt.Edge.LeftEdge
        elif pos.x() >= self.width()-band: edges |= Qt.Edge.RightEdge
        if pos.y() < band: edges |= Qt.Edge.TopEdge
        elif pos.y() >= self.height()-band: edges |= Qt.Edge.BottomEdge
        return edges

    def leaveEvent(self, event):
        self.unsetCursor()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        edges = self.edges_at(event.position().toPoint())
        horizontal = bool(edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge))
        vertical = bool(edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge))
        if horizontal and vertical:
            same = bool(edges & Qt.Edge.LeftEdge) == bool(edges & Qt.Edge.TopEdge)
            cursor = Qt.CursorShape.SizeFDiagCursor if same else Qt.CursorShape.SizeBDiagCursor
        elif horizontal: cursor = Qt.CursorShape.SizeHorCursor
        elif vertical: cursor = Qt.CursorShape.SizeVerCursor
        else: cursor = Qt.CursorShape.ArrowCursor
        self.setCursor(cursor)

    def mousePressEvent(self, event):
        edges = self.edges_at(event.position().toPoint())
        if edges and event.button() == Qt.MouseButton.LeftButton:
            handle = self.owner.windowHandle()
            if handle: handle.startSystemResize(edges)
            event.accept()
        else: super().mousePressEvent(event)
