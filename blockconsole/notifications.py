"""Nonmodal operation confirmations anchored to the application corner."""
from PySide6.QtCore import Qt, QEvent, QTimer, QPropertyAnimation, QEasingCurve, QSize
from PySide6.QtWidgets import QFrame, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGraphicsOpacityEffect
from .widgets import icon


class Notice(QFrame):
    def __init__(self, title, message, kind, owner):
        super().__init__(owner)
        self.owner = owner
        self.setObjectName({"success":"toastSuccess", "error":"toastError", "info":"toastInfo"}.get(kind, "toastInfo"))
        self.setMaximumWidth(350)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 10, 10)
        mark = QLabel()
        mark.setFixedSize(20, 20)
        mark.setPixmap(icon({"success":"check", "error":"warning", "info":"info"}.get(kind, "info"),
                            "#38d98b" if kind == "success" else "#ff747b" if kind == "error" else "#b99afa").pixmap(18, 18))
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        heading = QLabel(title, objectName="cardTitle")
        col.addWidget(heading)
        detail = QLabel(message, objectName="muted")
        detail.setWordWrap(True)
        detail.setMaximumWidth(275)
        col.addWidget(detail)
        row.addLayout(col, 1)
        close = QPushButton()
        close.setObjectName("toastClose")
        close.setIcon(icon("close", "#a9a2bc"))
        close.setIconSize(QSize(14, 14))
        close.setAccessibleName("Dismiss notification")
        close.setFixedSize(25, 25)
        close.clicked.connect(self.dismiss)
        row.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.effect = QGraphicsOpacityEffect(self)
        self.effect.setOpacity(0.0)
        self.setGraphicsEffect(self.effect)
        self.fade = QPropertyAnimation(self.effect, b"opacity", self)
        self.fade.setDuration(180)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dismiss)
        self.timer.start(7000 if kind == "error" else 4200)
        self.closing = False

    def dismiss(self):
        if self.closing: return
        self.closing = True
        self.timer.stop()
        self.fade.stop()
        self.fade.setStartValue(self.effect.opacity())
        self.fade.setEndValue(0.0)
        self.fade.finished.connect(self.remove)
        self.fade.start()

    def remove(self):
        self.owner.remove(self)


class NoticeStack(QWidget):
    def __init__(self, window, parent):
        super().__init__(parent)
        self.window = window
        self.host = parent
        self.notices = []
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(7)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        window.installEventFilter(self)
        parent.installEventFilter(self)
        self.hide()

    def add(self, title, message, kind):
        if len(self.notices) >= 4: self.remove(self.notices[0])
        notice = Notice(title, message, kind, self)
        self.notices.append(notice)
        self.layout.addWidget(notice)
        self.show()
        self.raise_()
        self.place()
        notice.show()
        notice.raise_()
        notice.update()
        # Start after the stack is visible so Qt paints the initial transparent frame.
        QTimer.singleShot(0, notice.fade.start)

    def remove(self, notice):
        if notice in self.notices: self.notices.remove(notice)
        self.layout.removeWidget(notice)
        notice.hide()
        notice.deleteLater()
        self.place()

    def place(self):
        if not self.notices:
            self.hide()
            return
        self.layout.activate()
        self.adjustSize()
        self.move(max(8, self.host.width()-self.width()-18),
                  max(8, self.host.height()-self.height()-18))

    def eventFilter(self, obj, event):
        if obj in (self.window, self.host) and event.type() == QEvent.Type.Resize:
            self.place()
        if obj is self and event.type() == QEvent.Type.LayoutRequest:
            QTimer.singleShot(0, self.place)
        return False


def notify(window, title, message="", kind="success"):
    stack = getattr(window, "_notice_stack", None)
    if stack is None:
        parent = window.centralWidget() or window
        stack = window._notice_stack = NoticeStack(window, parent)
        stack.installEventFilter(stack)
    stack.add(title, message, kind)
