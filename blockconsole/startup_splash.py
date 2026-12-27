"""Small animated handoff splash shown while the desktop UI initializes."""

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class _RotatingMark(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(52, 52)
        self._angle = 0.0
        self._renderer = QSvgRenderer(str(Path(__file__).with_name("nodra-mark.svg")))
        self._spin = QVariantAnimation(self)
        self._spin.setDuration(760)
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(360.0)
        self._spin.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._spin.valueChanged.connect(self._set_angle)
        self._spin.finished.connect(self._schedule_next_spin)

    def start(self):
        self._spin.start()

    def _set_angle(self, angle):
        self._angle = float(angle)
        self.update()

    def _schedule_next_spin(self):
        # A 760 ms eased turn followed by a 1.24 s pause gives a calm 2 s beat.
        QTimer.singleShot(1240, self.start)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(QPointF(self.width() / 2, self.height() / 2))
        painter.rotate(self._angle)
        self._renderer.render(painter, QRectF(-23, -23, 46, 46))


class StartupSplash(QWidget):
    """Frameless, compact splash with an eased logo turn every two seconds."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(300, 148)

        panel = QFrame(self)
        panel.setObjectName("splashPanel")
        panel.setGeometry(self.rect())
        panel.setStyleSheet(
            "QFrame#splashPanel { background: #171720; border: 1px solid #383744; border-radius: 18px; }"
            "QLabel { color: #F5F3FC; background: transparent; border: 0; }"
        )

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 17, 20, 15)
        layout.setSpacing(8)
        layout.addStretch(1)

        mark = _RotatingMark(panel)
        layout.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
        label = QLabel("Starting Nodra", panel)
        label.setFont(QFont("Inter", 13, QFont.Weight.DemiBold))
        layout.addWidget(label, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)

        self._mark = mark
        self._fade = None
        self._center_on_screen()

    def _center_on_screen(self):
        screen = self.screen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        self.move(geometry.center() - self.rect().center())

    def showEvent(self, event):
        super().showEvent(event)
        self.setWindowOpacity(0.0)
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(180)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade.start()
        self._fade = fade
        self._mark.start()

    def dismiss(self):
        if not self.isVisible():
            return
        if self._fade is not None:
            self._fade.stop()
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(160)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.Type.InCubic)
        fade.finished.connect(self.close)
        fade.start()
        self._fade = fade
