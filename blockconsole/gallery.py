"""Project gallery cards and an image viewer."""
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout,
    QScrollArea, QDialog, QPushButton)
from .richtext import image_service


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class GalleryCard(QFrame):
    opened = Signal(int)

    def __init__(self, entry, index):
        super().__init__()
        self.index = index
        self.setObjectName("contentCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self.image = QLabel("Loading image…")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setFixedHeight(115)
        layout.addWidget(self.image)
        title = QLabel(entry.title or "Gallery image", objectName="cardTitle")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        if entry.description:
            desc = QLabel(entry.description, objectName="muted")
            desc.setWordWrap(True)
            layout.addWidget(desc)
        layout.addStretch()
        if entry.created: layout.addWidget(QLabel(entry.created[:10], objectName="muted"))
        image_service().get(entry.url, self.loaded)

    def loaded(self, image):
        if image.isNull():
            self.image.setText("Image unavailable")
            return
        pix = QPixmap.fromImage(image)
        self.image.setPixmap(pix.scaled(220, 110, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton: self.opened.emit(self.index)
        else: super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space): self.opened.emit(self.index)
        else: super().keyPressEvent(event)


class GalleryViewer(QDialog):
    def __init__(self, entries, index, parent):
        super().__init__(parent)
        self.entries, self.index, self.image = entries, index, None
        self.setWindowTitle("Project gallery")
        self.resize(760, 550)
        layout = QVBoxLayout(self)
        self.title = QLabel(objectName="title")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.description = QLabel(objectName="muted")
        self.description.setWordWrap(True)
        layout.addWidget(self.description)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setMinimumSize(100, 100)
        layout.addWidget(self.picture, 1)
        row = QHBoxLayout()
        for label, action in (("Previous", lambda: self.navigate(-1)), ("Next", lambda: self.navigate(1)), ("Close", self.accept)):
            b = QPushButton(label)
            b.clicked.connect(action)
            row.addWidget(b)
        layout.addLayout(row)
        self.show_entry()

    def navigate(self, delta):
        self.index = (self.index + delta) % len(self.entries)
        self.show_entry()

    def show_entry(self):
        entry = self.entries[self.index]
        self.title.setText(f"{entry.title or 'Gallery image'}  ·  {self.index+1}/{len(self.entries)}")
        self.description.setText(entry.description or "")
        self.image = None
        self.picture.setText("Loading image…")
        index = self.index
        def loaded(image):
            if self.index != index: return
            if image.isNull(): self.picture.setText("Image unavailable")
            else:
                self.image = QPixmap.fromImage(image)
                self.fit()
        image_service().get(entry.url, loaded)

    def fit(self):
        if self.image and not self.image.isNull():
            self.picture.setPixmap(self.image.scaled(self.picture.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                     Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "picture"): self.fit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Left: self.navigate(-1)
        elif event.key() == Qt.Key.Key_Right: self.navigate(1)
        else: super().keyPressEvent(event)


class GalleryPage(QScrollArea):
    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.entries = entries
        self.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        for i, entry in enumerate(entries):
            card = GalleryCard(entry, i)
            card.opened.connect(self.open_image)
            grid.addWidget(card, i//3, i%3)
        self.setWidget(content)

    def open_image(self, index):
        exec_inline(GalleryViewer(self.entries, index, self))
