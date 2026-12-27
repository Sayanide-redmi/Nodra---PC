"""Small, bounded UI transitions."""
import hashlib
import math
import random
import time
from PySide6.QtCore import (Qt, QEvent, QObject, QTimer, QRect, QRectF, QSize, QPropertyAnimation,
                            QParallelAnimationGroup, QSequentialAnimationGroup, QVariantAnimation, QEasingCurve, QPointF)
from PySide6.QtGui import QColor, QPainter, QLinearGradient, QRadialGradient, QPainterPath, QRegion, QPixmap
from PySide6.QtWidgets import (QWidget, QStackedWidget, QLabel, QGraphicsOpacityEffect,
                               QAbstractItemView, QComboBox, QFrame, QHBoxLayout)


def mix_color(first, second, amount):
    amount = max(0.0, min(1.0, float(amount)))
    inverse = 1.0 - amount
    return QColor(round(first.red() * inverse + second.red() * amount),
                  round(first.green() * inverse + second.green() * amount),
                  round(first.blue() * inverse + second.blue() * amount))


class AmbientRoot(QWidget):
    """Low-resolution dark backdrop with slowly drifting coherent-noise spots."""
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.paused = False
        self._ambient_image = QPixmap()
        self._noise_image = QPixmap()
        self._cache_key = None
        self._frame_dirty = True
        self._epoch = time.monotonic()
        self._animation = QTimer(self)
        self._animation.setInterval(50)
        self._animation.timeout.connect(self.advance_ambient)

    def set_paused(self, paused):
        self.paused = bool(paused)
        if self.paused:
            self._animation.stop()
        elif self.isVisible() and not self._animation.isActive():
            self._animation.start()

    def advance_ambient(self):
        self._frame_dirty = True
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.paused and not self._animation.isActive():
            self._animation.start()

    def hideEvent(self, event):
        self._animation.stop()
        super().hideEvent(event)

    def refresh_theme(self):
        self._cache_key = None
        self.update()

    def paintEvent(self, event):
        from .theme import current_accent, current_secondary_accent, current_theme_style, theme_color
        width, height = self.width(), self.height()
        if width < 1 or height < 1:
            return
        accent = current_accent()
        secondary = current_secondary_accent()
        style = current_theme_style()
        key = (width, height, accent.name(), secondary.name(), style)
        if key != self._cache_key:
            seed_text = f"{width}:{height}:{accent.name()}:{secondary.name()}:{style}"
            self._seed = int.from_bytes(hashlib.sha256(seed_text.encode("utf-8")).digest()[:8], "big")
            self._cache_key = key
            self._frame_dirty = True
            self._noise_image = QPixmap()

        if self._frame_dirty:
            mesh_size = QSize(max(1, round(width * 0.48)), max(1, round(height * 0.48)))
            if self._noise_image.isNull() or self._noise_image.size() != mesh_size:
                self._noise_image = QPixmap(mesh_size)
                self._noise_image.fill(Qt.GlobalColor.transparent)
                noise_painter = QPainter(self._noise_image)
                noise_painter.setPen(Qt.PenStyle.NoPen)
                rng = random.Random(self._seed)
                noise_count = max(900, mesh_size.width() * mesh_size.height() // 180)
                for _ in range(noise_count):
                    shade = rng.choice((205, 230, 255))
                    alpha = rng.randint(2, 7)
                    noise_painter.setBrush(QColor(shade, shade, shade, alpha))
                    noise_painter.drawRect(rng.randrange(mesh_size.width()), rng.randrange(mesh_size.height()), 1, 1)
                noise_painter.end()
            self._ambient_image = QPixmap(mesh_size)
            painter = QPainter(self._ambient_image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(mesh_size.width() / width, mesh_size.height() / height)
            path = bottom_rounded_path(width, height, 18)
            base = QLinearGradient(0, 0, width, height)
            base.setColorAt(0, QColor("#08090b"))
            base.setColorAt(0.52, QColor(theme_color("#131219")))
            base.setColorAt(1, QColor("#07080a"))
            painter.fillPath(path, base)

            elapsed = time.monotonic() - self._epoch
            radius_base = max(width, height)
            ui_base = QColor(theme_color("#211e30"))
            for index in range(5):
                # Smooth value noise changes each spot's position and radius
                # along independent, slowly varying trajectories.
                x = width * (0.08 + 0.84 * coherent_noise(self._seed + index * 17, elapsed * 0.14))
                y = height * (0.08 + 0.84 * coherent_noise(self._seed + index * 43, elapsed * 0.12 + 9.1))
                radius = radius_base * (0.20 + 0.20 * coherent_noise(self._seed + index * 71, elapsed * 0.19 + 4.7))
                # Keep the highlight near the UI's panel color, with just
                # enough secondary accent to make the ambient spots readable.
                spot = mix_color(ui_base, secondary, 0.16)
                spot.setAlpha(176)
                glow = QRadialGradient(x, y, radius)
                glow.setColorAt(0, spot)
                middle = mix_color(ui_base, secondary, 0.08)
                middle.setAlpha(76)
                glow.setColorAt(0.58, middle)
                glow.setColorAt(1, QColor(secondary.red(), secondary.green(), secondary.blue(), 0))
                painter.fillPath(path, glow)

            painter.resetTransform()
            painter.drawPixmap(0, 0, self._noise_image)
            painter.end()
            self._frame_dirty = False

        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            target = QRectF(self.rect())
            source = QRectF(self._ambient_image.rect())
            p.drawPixmap(target, self._ambient_image, source)
        finally:
            p.end()


def bottom_rounded_path(width, height, radius):
    """Backdrop with square top corners and only the lower pair rounded."""
    r = min(radius, width / 2, height / 2)
    path = QPainterPath()
    path.moveTo(0, 0)
    path.lineTo(width, 0)
    path.lineTo(width, height - r)
    path.quadTo(width, height, width - r, height)
    path.lineTo(r, height)
    path.quadTo(0, height, 0, height - r)
    path.closeSubpath()
    return path


def coherent_noise(seed, position):
    """Deterministic smooth 1D value noise in [0, 1] for ambient motion."""
    left = math.floor(position)
    fraction = position - left
    blend = fraction * fraction * (3.0 - 2.0 * fraction)

    def lattice(index):
        value = (seed ^ (index * 0x9E3779B1)) & 0xFFFFFFFFFFFFFFFF
        value ^= value >> 30
        value = (value * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        value ^= value >> 27
        value = (value * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        value ^= value >> 31
        return value / 0xFFFFFFFFFFFFFFFF

    a, b = lattice(left), lattice(left + 1)
    return a + (b - a) * blend


def softened_snapshot(widget, factor=10):
    """Render once into a small cached pixmap; scaling it back creates a cheap blur."""
    width, height = widget.width(), widget.height()
    if width < 2 or height < 2:
        return QPixmap()
    image = widget.grab()
    return image.scaled(max(1, image.width() // factor), max(1, image.height() // factor),
                        Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)




class CardSheen(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.progress = -0.25
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(340)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.set_progress)
        self.animation.finished.connect(self.hide)

    def sweep(self):
        self.animation.stop()
        self.progress = -0.25
        self.show()
        self.raise_()
        self.animation.setStartValue(-0.25)
        self.animation.setEndValue(1.25)
        self.animation.start()

    def set_progress(self, value):
        self.progress = float(value)
        self.update()

    def paintEvent(self, event):
        from .theme import current_accent
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 13, 13)
        p.setClipPath(path)
        x = self.width() * self.progress
        gradient = QLinearGradient(x-self.width()*0.18, 0, x+self.width()*0.18, 0)
        color = current_accent()
        color.setAlpha(0)
        gradient.setColorAt(0, color)
        color.setAlpha(20)
        gradient.setColorAt(0.5, color)
        color.setAlpha(0)
        gradient.setColorAt(1, color)
        p.fillPath(path, gradient)


class CardHoverMotion(QObject):
    """Animate only the card under the pointer; keep every effect short and local."""
    def eventFilter(self, obj, event):
        if event.type() not in (QEvent.Type.Enter, QEvent.Type.Leave):
            return False
        if not isinstance(obj, QWidget):
            return False
        card = obj
        # Keep graphics effects off dashboard/server rows: Qt can drop those
        # subtree repaints inside scrollable, translucent dialogs on Windows.
        while card and not (isinstance(card, QFrame) and card.objectName() == "contentCard"):
            card = card.parentWidget()
        if not card:
            return False
        if event.type() == QEvent.Type.Enter and not getattr(card, "_hovered", False):
            self.raise_card(card)
        elif event.type() == QEvent.Type.Leave:
            QTimer.singleShot(45, lambda target=card: self.lower_card(target) if not target.underMouse() else None)
        return False

    def raise_card(self, card):
        card._hovered = True
        effect = getattr(card, "_hover_shadow", None)
        if effect is None:
            from PySide6.QtWidgets import QGraphicsDropShadowEffect
            effect = QGraphicsDropShadowEffect(card)
            effect.setBlurRadius(2)
            effect.setOffset(0, 2)
            card.setGraphicsEffect(effect)
            card._hover_shadow = effect
        accent = QColor("#b99afa")
        try:
            from .theme import current_accent
            accent = current_accent()
        except RuntimeError:
            pass
        accent.setAlpha(54)
        effect.setColor(accent)
        old = getattr(card, "_hover_anim", None)
        if old:
            old.stop()
        group = QParallelAnimationGroup(card)
        blur = QPropertyAnimation(effect, b"blurRadius", group)
        blur.setDuration(150)
        blur.setStartValue(effect.blurRadius())
        blur.setEndValue(12.0)
        lift = QPropertyAnimation(effect, b"offset", group)
        lift.setDuration(150)
        lift.setStartValue(effect.offset())
        lift.setEndValue(QPointF(0, 0))
        for animation in (blur, lift):
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(animation)
        card._hover_anim = group
        group.start()
        sheen = getattr(card, "_hover_sheen", None)
        if sheen is None:
            sheen = CardSheen(card)
            card._hover_sheen = sheen
        sheen.setGeometry(card.rect())
        sheen.sweep()

    def lower_card(self, card):
        card._hovered = False
        effect = getattr(card, "_hover_shadow", None)
        if effect is None:
            return
        old = getattr(card, "_hover_anim", None)
        if old:
            old.stop()
        group = QParallelAnimationGroup(card)
        blur = QPropertyAnimation(effect, b"blurRadius", group)
        blur.setDuration(130)
        blur.setStartValue(effect.blurRadius())
        blur.setEndValue(2.0)
        lift = QPropertyAnimation(effect, b"offset", group)
        lift.setDuration(130)
        lift.setStartValue(effect.offset())
        lift.setEndValue(QPointF(0, 2))
        for animation in (blur, lift):
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(animation)
        card._hover_anim = group
        group.start()


class BlurSnapshot(QWidget):
    """Cached low-resolution blur overlay, transparent to input."""
    def __init__(self, pixmap, parent):
        super().__init__(parent)
        self.pixmap = pixmap
        self.opacity = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def set_pixmap(self, pixmap):
        self.pixmap = pixmap
        self.update()

    def set_opacity(self, value):
        self.opacity = float(value)
        self.update()

    def paintEvent(self, event):
        if self.pixmap.isNull() or self.opacity <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(self.opacity)
        painter.drawPixmap(self.rect(), self.pixmap)
        painter.end()


class AnimatedStack(QStackedWidget):
    """Blur the content pane, switch underneath, then clear the blur."""
    def __init__(self):
        super().__init__()
        self.transition = None
        self.snapshot = None
        self._queued_index = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.snapshot:
            self.snapshot.setGeometry(self.rect())

    def setCurrentIndex(self, index):
        old = self.currentIndex()
        if old == index or old < 0 or not self.isVisible():
            return super().setCurrentIndex(index)
        if self.transition:
            self.transition.stop()
            self.transition.deleteLater()
            self.transition = None
        if self.snapshot:
            self.snapshot.hide()
            self.snapshot.deleteLater()
            self.snapshot = None
        old_blur = softened_snapshot(self.currentWidget(), 10)
        snap = BlurSnapshot(old_blur, self)
        snap.setGeometry(self.rect())
        snap.show()
        snap.raise_()

        sequence = QSequentialAnimationGroup(self)
        blur_in = QVariantAnimation(sequence)
        blur_in.setDuration(135)
        blur_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        blur_in.setStartValue(0.0)
        blur_in.setEndValue(1.0)
        blur_in.valueChanged.connect(snap.set_opacity)
        blur_out = QVariantAnimation(sequence)
        blur_out.setDuration(390)
        blur_out.setEasingCurve(QEasingCurve.Type.OutCubic)
        blur_out.setStartValue(1.0)
        blur_out.setEndValue(0.0)
        blur_out.valueChanged.connect(snap.set_opacity)

        def switch_under_blur():
            if self.snapshot is not snap:
                return
            QStackedWidget.setCurrentIndex(self, index)
            snap.set_pixmap(softened_snapshot(self.currentWidget(), 10))

        blur_in.finished.connect(switch_under_blur)
        sequence.addAnimation(blur_in)
        sequence.addAnimation(blur_out)
        self.snapshot, self.transition = snap, sequence

        def finish():
            snap.hide()
            snap.deleteLater()
            sequence.deleteLater()
            if self.snapshot is snap:
                self.snapshot = self.transition = None
        sequence.finished.connect(finish)
        sequence.start()


class RoundedPopups(QObject):
    """Clip combo popups to rounded corners on platforms with square popup windows."""
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QAbstractItemView):
            parent = obj.parentWidget()
            while parent and not isinstance(parent, QComboBox):
                parent = parent.parentWidget()
            if parent:
                popup = obj.window()
                QTimer.singleShot(0, lambda p=popup: self.round_popup(p))
        return False

    @staticmethod
    def round_popup(popup):
        try:
            path = QPainterPath()
            path.addRoundedRect(QRectF(popup.rect()), 10, 10)
            popup.setMask(QRegion(path.toFillPolygon().toPolygon()))
            if popup.isVisible() and popup.isWindow():
                previous = getattr(popup, "_fade", None)
                if previous: previous.stop()
                fade = QPropertyAnimation(popup, b"windowOpacity", popup)
                fade.setDuration(140)
                fade.setStartValue(0.25)
                fade.setEndValue(1.0)
                fade.setEasingCurve(QEasingCurve.Type.OutCubic)
                popup._fade = fade
                fade.start()
        except RuntimeError:
            pass


def reveal(widget, start, end, duration=260):
    """Animate a panel's geometry and opacity. Keep the group alive on the widget."""
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    group = QParallelAnimationGroup(widget)
    slide = QPropertyAnimation(widget, b"geometry", group)
    slide.setDuration(duration)
    slide.setStartValue(start)
    slide.setEndValue(end)
    fade = QPropertyAnimation(effect, b"opacity", group)
    fade.setDuration(duration)
    fade.setStartValue(0.0)
    fade.setEndValue(1.0)
    for anim in (slide, fade): anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    group.addAnimation(slide)
    group.addAnimation(fade)
    widget._reveal = group
    group.start()
    return group


def fade_in(widget, delay=0):
    def start():
        try:
            if not widget.isVisible(): return
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
            animation = QPropertyAnimation(effect, b"opacity", widget)
            animation.setDuration(180)
            animation.setStartValue(0.0)
            animation.setEndValue(1.0)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            def finish():
                widget.setGraphicsEffect(None)
                animation.deleteLater()
            animation.finished.connect(finish)
            widget._fade_in = animation
            animation.start()
        except RuntimeError:
            pass
    QTimer.singleShot(delay, start)


def toast(window, message):
    from .notifications import notify
    notify(window, "Nodra", message, "info")
