"""Responsive catalog cards with gallery and compact list layouts."""
import hashlib
from PySide6.QtCore import Qt, Signal, QTimer, QRectF, Property, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QPainterPath, QLinearGradient, QPixmap, QPen
from PySide6.QtWidgets import (QWidget, QFrame, QScrollArea, QGridLayout, QVBoxLayout,
    QHBoxLayout, QLabel, QSizePolicy, QStackedLayout)
from .theme import GlowButton, current_accent, theme_color
from .badges import badges, age


def text_label(text, name=""):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    if name: w.setObjectName(name)
    return w


def compact_count(n):
    for limit, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= limit: return f"{n / limit:.1f}{suffix}"
    return str(n)


class Cover(QWidget):
    def __init__(self, project, logo_only=False):
        super().__init__()
        self.project, self.logo_only = project, logo_only
        self.cover, self.icon = QPixmap(), QPixmap()
        self._scaled_cover = QPixmap()
        self._cover_size = None
        if logo_only: self.setFixedSize(56, 56)
        else: self.setFixedHeight(94)

    def set_image(self, role, pixmap):
        if role == "cover":
            self.cover = pixmap
            self._cover_size = None
        else: self.icon = pixmap
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect, 10, 10)
        p.setClipPath(clip)
        hue = int(hashlib.sha256(self.project.id.encode()).hexdigest()[:4], 16) % 360
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0, QColor.fromHsl(hue, 65, 58))
        gradient.setColorAt(1, QColor.fromHsl((hue+35) % 360, 65, 30))
        p.fillRect(rect, gradient)
        if not self.logo_only and not self.cover.isNull():
            size = self.size()
            if self._cover_size != size:
                self._scaled_cover = self.cover.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                      Qt.TransformationMode.SmoothTransformation)
                self._cover_size = size
            scaled = self._scaled_cover
            p.drawPixmap((self.width()-scaled.width())//2, (self.height()-scaled.height())//2, scaled)
        target = rect.adjusted(3, 3, -3, -3) if self.logo_only else QRectF(9, 43, 42, 42)
        p.setClipping(False)
        p.setPen(QColor(theme_color("#514565")))
        p.setBrush(QColor(theme_color("#262136")))
        p.drawRoundedRect(target, 8, 8)
        clip = QPainterPath()
        clip.addRoundedRect(target.adjusted(2, 2, -2, -2), 6, 6)
        p.setClipPath(clip)
        if not self.icon.isNull():
            p.drawPixmap(target.adjusted(2, 2, -2, -2), self.icon, QRectF(self.icon.rect()))
        else:
            p.setPen(QColor(theme_color("#f3eaff")))
            p.drawText(target, Qt.AlignmentFlag.AlignCenter, self.project.title[:1].upper())
        p.end()


class ProjectCard(QFrame):
    selected = Signal(object)
    versions = Signal(object)

    def __init__(self, project):
        super().__init__()
        self.project = project
        self.setObjectName("contentCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(project.title)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._hover = 0.0
        self.fade = QPropertyAnimation(self, b"hover", self)
        self.fade.setDuration(180)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(9, 9, 9, 9)
        self.stack = QStackedLayout()
        outer.addLayout(self.stack)
        gallery = QWidget()
        col = QVBoxLayout(gallery)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.cover = Cover(project)
        col.addWidget(self.cover)
        col.addWidget(text_label(project.title, "cardTitle"))
        desc = text_label(project.description, "cardDesc")
        desc.setWordWrap(True)
        desc.setFixedHeight(34)
        col.addWidget(desc)
        col.addWidget(text_label("↓ " + compact_count(project.downloads), "muted"))
        self.stack.addWidget(gallery)
        listing = QWidget()
        row = QHBoxLayout(listing)
        row.setContentsMargins(0, 0, 0, 0)
        self.logo = Cover(project, True)
        row.addWidget(self.logo)
        labels = QVBoxLayout()
        labels.setSpacing(2)
        heading = QHBoxLayout()
        heading.setSpacing(8)
        heading.addWidget(text_label(project.title, "cardTitle"))
        heading.addWidget(text_label("by " + (project.author or "Unknown"), "muted"))
        heading.addStretch()
        labels.addLayout(heading)
        summary = text_label(project.description, "cardDesc")
        summary.setWordWrap(True)
        summary.setMaximumHeight(38)
        labels.addWidget(summary)
        tags = [(x, True) for x in project.loaders[:3]] + [(x.title(), False) for x in project.categories[:2]]
        if project.client == "required" and project.server == "required":
            tags.insert(0, ("Client and server", False))
        elif project.server in ("required", "optional"): tags.insert(0, ("Server", False))
        elif project.client in ("required", "optional"): tags.insert(0, ("Client", False))
        labels.addWidget(badges(tags, 430))
        row.addLayout(labels, 1)
        stats = QVBoxLayout()
        stats.addWidget(text_label("↓ " + compact_count(project.downloads), "muted"))
        if project.updated: stats.addWidget(text_label("Updated " + age(project.updated), "muted"))
        row.addLayout(stats)
        self.download_button = GlowButton("Download")
        self.download_button.setObjectName("primary")
        self.download_button.clicked.connect(lambda: self.versions.emit(self.project))
        row.addWidget(self.download_button)
        self.stack.addWidget(listing)
        self.set_mode("List")

    def set_mode(self, mode):
        self.stack.setCurrentIndex(1 if mode == "List" else 0)
        self.setFixedHeight(112 if mode == "List" else 202)
        self.setMinimumWidth(0 if mode == "List" else 180)

    def set_image(self, role, pixmap):
        self.cover.set_image(role, pixmap)
        self.logo.set_image(role, pixmap)

    def get_hover(self): return self._hover
    def set_hover(self, value):
        self._hover = value
        self.update()
    hover = Property(float, get_hover, set_hover)

    def animate_hover(self, value):
        self.fade.stop()
        self.fade.setStartValue(self._hover)
        self.fade.setEndValue(value)
        self.fade.start()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.animate_hover(1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.animate_hover(0.0)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._hover:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            c = current_accent()
            c.setAlpha(int(125 * self._hover))
            p.setPen(QPen(c, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.project)
            event.accept()
        else: super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.selected.emit(self.project)
        else: super().keyPressEvent(event)


class CardGrid(QScrollArea):
    selected = Signal(object)
    versions = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("cardScroll")
        self.setWidgetResizable(True)
        self.viewport().setObjectName("cardViewport")
        self.container = QWidget()
        self.container.setObjectName("cardContainer")
        self.grid = QGridLayout(self.container)
        self.grid.setContentsMargins(6, 6, 6, 6)
        self.grid.setSpacing(8)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(self.container)
        self.cards = []
        self.columns = 0
        self.mode = "List"
        self._reflow_pending = False
        self.setMinimumHeight(160)

    def set_projects(self, projects):
        for card in self.cards:
            self.grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards = []
        for project in projects:
            card = ProjectCard(project)
            card.set_mode(self.mode)
            card.selected.connect(self.selected)
            card.versions.connect(self.versions)
            self.cards.append(card)
        self.columns = 0
        self.reflow()
        self.verticalScrollBar().setValue(0)

    def set_mode(self, mode):
        if mode == self.mode: return
        self.mode = mode
        for card in self.cards: card.set_mode(mode)
        self.columns = 0
        self.reflow()

    def reflow(self):
        self._reflow_pending = False
        columns = 1 if self.mode == "List" else max(1, min(4, (self.viewport().width()-12)//200))
        if columns == self.columns: return
        self.columns = columns
        for card in self.cards: self.grid.removeWidget(card)
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i//columns, i % columns)
            card.show()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._reflow_pending:
            self._reflow_pending = True
            QTimer.singleShot(0, self.reflow)

    def card_for(self, project):
        return next((card for card in self.cards if card.project.id == project.id), None)

