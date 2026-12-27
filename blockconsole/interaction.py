"""Bounded, shared wheel and hover transitions for lists and popup menus."""
from PySide6.QtCore import QObject, QEvent, Qt, QRectF, QVariantAnimation, QPropertyAnimation, QEasingCurve, QTimer
from PySide6.QtGui import QPainter, QCursor
from PySide6.QtWidgets import (QAbstractScrollArea, QAbstractItemView, QListWidget,
    QTreeWidget, QComboBox, QStyledItemDelegate, QStyle, QWidget, QPlainTextEdit)
from .theme import current_accent

WHEEL_PIXELS = 28
FAST_WHEEL_PIXELS = 60


class HoverRows(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.rect = QRectF()
        self.target = QRectF()
        self.opacity = 0.0
        self.move = QVariantAnimation(self)
        self.move.setDuration(160)
        self.move.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.move.valueChanged.connect(self.update_rect)
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(130)
        self.fade.valueChanged.connect(self.update_opacity)
        self.scroll_sync = QTimer(self)
        self.scroll_sync.setSingleShot(True)
        self.scroll_sync.timeout.connect(self.sync_hover)
        view.verticalScrollBar().valueChanged.connect(self.schedule_hover_sync)
        view.horizontalScrollBar().valueChanged.connect(self.schedule_hover_sync)
        view.viewport().setMouseTracking(True)
        view.viewport().installEventFilter(self)

    def update_rect(self, rect):
        old = self.rect
        self.rect = QRectF(rect)
        self.view.viewport().update(old.united(self.rect).toAlignedRect())

    def update_opacity(self, value):
        self.opacity = value
        self.view.viewport().update(self.rect.toAlignedRect())

    def fade_to(self, value):
        self.fade.stop()
        self.fade.setStartValue(self.opacity)
        self.fade.setEndValue(value)
        self.fade.start()

    def schedule_hover_sync(self, *_):
        # Scrolling moves the row under a stationary pointer without producing
        # MouseMove. Coalesce bar updates and refresh against the visible rows.
        if not self.scroll_sync.isActive():
            self.scroll_sync.start(0)

    def sync_hover(self):
        viewport = self.view.viewport()
        self.update_hover_at(viewport.mapFromGlobal(QCursor.pos()))

    def update_hover_at(self, pos):
        index = self.view.indexAt(pos)
        if index.isValid():
            rect = QRectF(self.view.visualRect(index)).adjusted(2, 1, -2, -1)
            if rect != self.target:
                self.target = rect
                self.move.stop()
                self.move.setStartValue(self.rect if not self.rect.isEmpty() and self.opacity else rect)
                self.move.setEndValue(rect)
                self.move.start()
            if self.opacity < 0.9 and self.fade.state() != QVariantAnimation.State.Running:
                self.fade_to(1.0)
        elif not self.target.isEmpty():
            self.target = QRectF()
            self.move.stop()
            self.fade_to(0.0)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseMove:
            self.update_hover_at(event.position().toPoint())
        elif event.type() in (QEvent.Type.Leave, QEvent.Type.Hide):
            self.target = QRectF()
            self.move.stop()
            if event.type() == QEvent.Type.Hide:
                self.fade.stop()
                self.opacity = 0.0
            else:
                self.fade_to(0.0)
        return False

    def paint(self, painter, option, index):
        option.state &= ~QStyle.StateFlag.State_MouseOver
        super().paint(painter, option, index)
        if self.opacity and self.rect.intersects(QRectF(option.rect)):
            painter.save()
            painter.setClipRect(option.rect)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            color = current_accent()
            color.setAlpha(round(45*self.opacity))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(self.rect, 7, 7)
            painter.restore()


class SlidingHighlight(QWidget):
    """One moving highlight for a group of sibling navigation buttons."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.anim = QPropertyAnimation(self, b"geometry", self)
        self.anim.setDuration(170)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hide()
        self.lower()

    def move_to(self, button):
        if not button or not button.isVisible(): return
        # Give the moving pill extra left inset room for the nav icon.
        rect = button.geometry().adjusted(-5, 1, 0, -1)
        if not self.isVisible():
            self.setGeometry(rect)
            self.show()
            self.lower()
            return
        if self.anim.endValue() == rect and self.anim.state() == QPropertyAnimation.State.Running: return
        self.anim.stop()
        if self.geometry() == rect: return
        self.anim.setStartValue(self.geometry())
        self.anim.setEndValue(rect)
        self.anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = current_accent().darker(145)
        color.setAlpha(38)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(self.rect()), 9, 9)


def is_combo_view(view):
    parent = view.parentWidget()
    while parent:
        if isinstance(parent, QComboBox): return True
        parent = parent.parentWidget()
    return False


class MouseButtonNavigation(QObject):
    """Map mouse side buttons to history in the active Files or Discover view."""
    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Type.MouseButtonPress:
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.window:
            return False
        if not self.window.isActiveWindow():
            return False
        button = event.button()
        if button not in (Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton):
            return False
        index = self.window.tabs.currentIndex()
        if not 0 <= index < len(self.window.tabs.buttons):
            return False
        page = self.window.tabs.buttons[index].text()
        delta = -1 if button == Qt.MouseButton.BackButton else 1
        if page == "Files":
            (self.window.files.back if delta < 0 else self.window.files.forward)()
        elif page == "Discover" and self.window.browser.overlay:
            self.window.browser.navigate_project(delta)
        else:
            return False
        event.accept()
        return True


class SmoothInteraction(QObject):
    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.Show and isinstance(obj, QAbstractItemView):
            if isinstance(obj, (QListWidget, QTreeWidget)) or is_combo_view(obj):
                if not hasattr(obj, "_hover_rows"):
                    obj.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
                    obj._hover_rows = HoverRows(obj)
                    obj.setItemDelegate(obj._hover_rows)
        if kind != QEvent.Type.Wheel or event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return False
        if not event.angleDelta().y() or not hasattr(obj, "parentWidget"): return False
        area = obj
        while area and not isinstance(area, QAbstractScrollArea):
            area = area.parentWidget()
        if not area: return False
        bar = area.verticalScrollBar()
        if bar.maximum() <= bar.minimum(): return False
        animation = getattr(bar, "_smooth", None)
        running = animation and animation.state() == QPropertyAnimation.State.Running
        old = getattr(bar, "_target", bar.value()) if running else bar.value()
        if isinstance(area, QPlainTextEdit):
            # Plain text scrollbars count lines rather than pixels.
            step = max(1, round(bar.singleStep() * 2))
        else:
            step = area.property("wheelPixels") or WHEEL_PIXELS
        delta = max(-step * 3, min(step * 3, event.angleDelta().y() / 120 * step))
        target = max(bar.minimum(), min(bar.maximum(), round(old-delta)))
        if target == old and not running: return False
        if not animation:
            animation = QPropertyAnimation(bar, b"value", bar)
            animation.setDuration(230)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            bar._smooth = animation
        animation.stop()
        bar._target = target
        animation.setStartValue(bar.value())
        animation.setEndValue(target)
        animation.start()
        event.accept()
        return True
