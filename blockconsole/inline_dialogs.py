"""In-window dialogs with a cached, softened workspace backdrop."""
from PySide6.QtCore import Qt, QEvent, QEventLoop, QRect, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QColor, QPixmap
from PySide6.QtWidgets import QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QComboBox, QMessageBox
from .motion import softened_snapshot


def workspace(parent):
    if parent is None: return None
    window = parent.window()
    return window.findChild(QWidget, "workspace")


def blurred_snapshot(widget):
    if not widget or widget.width() < 2 or widget.height() < 2:
        return QPixmap()
    return softened_snapshot(widget, 10)


class InlineLayer(QWidget):
    def __init__(self, host):
        snapshot = blurred_snapshot(host)
        super().__init__(host)
        self.host, self.snapshot = host, snapshot
        self.blur_opacity = 1.0
        self.setGeometry(host.rect())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        host.installEventFilter(self)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(self.blur_opacity)
        if not self.snapshot.isNull(): p.drawPixmap(self.rect(), self.snapshot)
        p.fillRect(self.rect(), QColor(12, 10, 22, 115))

    def eventFilter(self, obj, event):
        if obj is self.host and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.host.rect())
            self.position_dialog()
        return False

    def position_dialog(self):
        dialog = getattr(self, "dialog", None)
        if not dialog: return
        bounds = self.rect().adjusted(14, 14, -14, -14)
        hint = getattr(self, "desired_size", dialog.sizeHint())
        width = min(bounds.width(), max(340, hint.width()))
        height = min(bounds.height(), max(140, hint.height()))
        dialog.setGeometry(QRect(bounds.center().x()-width//2, bounds.center().y()-height//2, width, height))


def exec_inline(dialog):
    host = workspace(dialog.parentWidget())
    if not host: return dialog.exec()
    original_parent, flags = dialog.parentWidget(), dialog.windowFlags()
    desired = dialog.sizeHint().expandedTo(dialog.size()) if dialog.testAttribute(Qt.WidgetAttribute.WA_Resized) else dialog.sizeHint()
    layer = InlineLayer(host)
    layer.dialog, layer.desired_size = dialog, desired
    dialog.setParent(layer, Qt.WindowType.Widget)
    from .theme import theme_color
    dialog.setStyleSheet("QDialog, QWizard { background:" + theme_color("#292438") +
        "; border:1px solid " + theme_color("#514563") + "; border-radius:14px; }")
    dialog.setModal(False)
    layer.position_dialog()
    loop = QEventLoop()
    dialog.finished.connect(loop.quit)
    layer.show()
    layer.raise_()
    dialog.show()
    dialog.setFocus()
    loop.exec()
    result = dialog.result()
    dialog.hide()
    dialog.finished.disconnect(loop.quit)
    fade_loop = QEventLoop()
    fade = QVariantAnimation(layer)
    fade.setDuration(135)
    fade.setEasingCurve(QEasingCurve.Type.OutCubic)
    fade.setStartValue(1.0)
    fade.setEndValue(0.0)
    fade.valueChanged.connect(lambda value: setattr(layer, "blur_opacity", float(value)) or layer.update())
    fade.finished.connect(fade_loop.quit)
    fade.start()
    fade_loop.exec()
    dialog.setParent(original_parent, flags)
    layer.hide()
    host.removeEventFilter(layer)
    layer.deleteLater()
    return result


class Prompt(QDialog):
    def __init__(self, parent, title, message):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(22, 18, 22, 18)
        self.layout.setSpacing(12)
        self.layout.addWidget(QLabel(title, objectName="title"))
        label = QLabel(message, objectName="muted")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setMinimumWidth(310)
        self.layout.addWidget(label)

    def buttons(self, options):
        row = QHBoxLayout()
        row.addStretch()
        for title, action in options:
            b = QPushButton(title)
            b.clicked.connect(lambda checked=False, callback=action: callback())
            row.addWidget(b)
        self.layout.addLayout(row)


class MessageBox(QMessageBox):
    @staticmethod
    def show_message(parent, title, message, buttons):
        dialog = Prompt(parent, title, message)
        result = [QMessageBox.StandardButton.NoButton]
        labels = (("Save", QMessageBox.StandardButton.Save), ("Discard", QMessageBox.StandardButton.Discard),
                  ("Yes", QMessageBox.StandardButton.Yes), ("No", QMessageBox.StandardButton.No),
                  ("OK", QMessageBox.StandardButton.Ok), ("Cancel", QMessageBox.StandardButton.Cancel))
        def choose(value):
            result[0] = value
            dialog.accept()
        dialog.buttons([(name, lambda v=value: choose(v)) for name, value in labels if buttons & value])
        exec_inline(dialog)
        return result[0]

    @staticmethod
    def warning(parent, title, message):
        return MessageBox.show_message(parent, title, message, QMessageBox.StandardButton.Ok)

    information = warning

    @staticmethod
    def question(parent, title, message, buttons=QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No):
        return MessageBox.show_message(parent, title, message, buttons)


class InputDialog:
    @staticmethod
    def getText(parent, title, label, mode=QLineEdit.EchoMode.Normal, text=""):
        dialog = Prompt(parent, title, label)
        field = QLineEdit(text)
        field.setEchoMode(mode)
        dialog.layout.addWidget(field)
        dialog.buttons([("Cancel", dialog.reject), ("OK", dialog.accept)])
        field.returnPressed.connect(dialog.accept)
        ok = bool(exec_inline(dialog))
        return field.text(), ok

    @staticmethod
    def getItem(parent, title, label, items, current=0, editable=True):
        dialog = Prompt(parent, title, label)
        field = QComboBox()
        field.addItems(items)
        field.setCurrentIndex(current)
        field.setEditable(editable)
        dialog.layout.addWidget(field)
        dialog.buttons([("Cancel", dialog.reject), ("OK", dialog.accept)])
        ok = bool(exec_inline(dialog))
        return field.currentText(), ok
