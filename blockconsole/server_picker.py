"""Searchable in-app server picker."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QScrollArea, QWidget, QPushButton)
from .server_controls import ServerControl, StateBadge, LoaderBadge, profile_loader
from .widgets import ThemedIconLabel


class ServerRow(QFrame):
    def __init__(self, picker, profile):
        super().__init__()
        self.picker, self.profile = picker, profile
        self.setObjectName("dashboardCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 12, 10)
        row.addWidget(ThemedIconLabel("server", size=24))
        labels = QVBoxLayout()
        heading = QHBoxLayout()
        title = QLabel(profile.name, objectName="cardTitle")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        title.setTextFormat(Qt.TextFormat.PlainText)
        heading.addWidget(title)
        heading.addWidget(LoaderBadge(profile_loader(profile)), 0, Qt.AlignmentFlag.AlignLeft)
        heading.addStretch()
        labels.addLayout(heading)
        location = QLabel(profile.join_address or profile.folder, objectName="muted")
        location.setTextFormat(Qt.TextFormat.PlainText)
        location.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        labels.addWidget(location)
        row.addLayout(labels, 1)
        self.state = StateBadge()
        self.state.set_state(picker.owner.status(profile.id))
        row.addWidget(self.state)
        self.control = ServerControl(picker.owner, profile.id, compact=True)
        self.control.sync()
        row.addWidget(self.control)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.picker.choose(self.profile.id)
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.picker.choose(self.profile.id)
        else:
            super().keyPressEvent(event)


class ServerPicker(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.owner = window
        self.choice = None
        self.action = None
        self.signature = None
        self.setWindowTitle("Your servers")
        self.resize(720, 490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        top = QHBoxLayout()
        top.addWidget(ThemedIconLabel("server", size=22))
        top.addWidget(QLabel("Your Servers", objectName="title"))
        top.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search Servers…")
        self.search.setMaximumWidth(240)
        top.addWidget(self.search)
        layout.addLayout(top)
        sub = QHBoxLayout()
        sub.addWidget(QLabel("Select a Server to manage it.", objectName="muted"), 1)
        create = QPushButton("＋  Create Server")
        create.setObjectName("primary")
        create.setStyleSheet("QPushButton { background:#18834e; color:white; border:0; border-radius:9px; padding:9px 15px; }"
                             "QPushButton:hover { background:#21a965; }")
        create.clicked.connect(lambda: self.request("create"))
        sub.addWidget(create)
        layout.addLayout(sub)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.rows = QVBoxLayout(self.content)
        self.rows.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll, 1)
        footer = QHBoxLayout()
        imp = QPushButton("Import folder")
        imp.clicked.connect(lambda: self.request("import"))
        footer.addWidget(imp)
        footer.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        footer.addWidget(close)
        layout.addLayout(footer)
        self.search.textChanged.connect(self.filter_rows)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def refresh(self, force=False):
        signature = tuple((p.id, p.name, p.folder, p.join_address, self.owner.status(p.id),
            bool(self.owner.active.get(p.id) and self.owner.active[p.id].stopping),
            p.id in self.owner.maintenance) for p in self.owner.profiles)
        if not force and signature == self.signature:
            return
        had_focus = self.search.hasFocus()
        cursor = self.search.cursorPosition()
        self.signature = signature
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget() and item.widget() is not getattr(self, "empty", None):
                item.widget().deleteLater()
        self.row_widgets = []
        for profile in self.owner.profiles:
            row = ServerRow(self, profile)
            self.rows.addWidget(row)
            self.row_widgets.append(row)
        self.filter_rows(self.search.text())
        if had_focus:
            self.search.setFocus(Qt.FocusReason.OtherFocusReason)
            self.search.setCursorPosition(min(cursor, len(self.search.text())))

    def filter_rows(self, query):
        query = query.casefold().strip()
        matches = 0
        for row in getattr(self, "row_widgets", ()):
            p = row.profile
            visible = query in (p.name + " " + p.description + " " + p.folder + " " + p.join_address).casefold()
            row.setVisible(visible)
            matches += int(visible)
        if not hasattr(self, "empty"):
            self.empty = QWidget()
            line = QHBoxLayout(self.empty)
            line.addWidget(ThemedIconLabel("search", size=18))
            self.empty_label = QLabel("", objectName="muted")
            line.addWidget(self.empty_label)
            line.addStretch()
            self.rows.addWidget(self.empty)
        self.empty_label.setText("No Matching Servers." if query else "No Servers Yet.")
        self.empty.setVisible(matches == 0)

    def choose(self, ident):
        self.choice = ident
        self.accept()

    def request(self, action):
        self.action = action
        self.accept()
