"""Version selection and recursive dependency previews."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QListWidget, QListWidgetItem, QPushButton)
from .theme import GlowButton


class DependencyPreview(QWidget):
    ready = Signal(object)

    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.generation = 0
        self.pending = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 4, 0, 4)
        col.addWidget(QLabel("Required dependencies", objectName="section"))
        self.list = QListWidget()
        self.list.setMaximumHeight(125)
        col.addWidget(self.list)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(220)
        self.timer.timeout.connect(self.start)

    def load(self, project, file, game, loader):
        self.generation += 1
        self.pending = (project, file, game, loader)
        self.list.clear()
        self.list.addItem("Checking dependencies…")
        self.ready.emit(None)
        self.timer.start()

    def start(self):
        generation = self.generation
        def done(plan):
            if generation != self.generation: return
            self.list.clear()
            for entry in plan[1:]:
                self.list.addItem(f"{entry.title}  ·  {entry.file.name}  ·  {entry.status}")
            if len(plan) == 1: self.list.addItem("No required dependencies.")
            self.ready.emit(plan)
        def failed(error):
            if generation != self.generation: return
            self.list.clear()
            self.list.addItem(error)
            self.ready.emit(None)
        self.browser.plan(*self.pending, done, failed)


class DownloadDialog(QDialog):
    def __init__(self, browser, project, initial=None):
        super().__init__(browser)
        self.browser, self.project, self.initial = browser, project, initial
        self.plan = None
        self.files = []
        self.generation = 0
        self.reload_timer = QTimer(self)
        self.reload_timer.setSingleShot(True)
        self.reload_timer.setInterval(250)
        self.reload_timer.timeout.connect(self.reload)
        self.setWindowTitle("Download " + project.title)
        self.setMinimumWidth(510)
        col = QVBoxLayout(self)
        col.addWidget(QLabel("Download " + project.title, objectName="title"))
        col.addWidget(QLabel("Choose a compatible file. Required dependencies are included.", objectName="muted"))
        row = QHBoxLayout()
        self.game, self.loader = QComboBox(), QComboBox()
        self.game.setEditable(True)
        self.game.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.game.addItems([browser.game.itemText(i) for i in range(browser.game.count())])
        self.game.setCurrentText(browser.game.currentText())
        self.loader.addItems(["Any", "Fabric", "Quilt", "Forge", "NeoForge", "Paper", "Velocity"])
        self.loader.setCurrentText(browser.loader.currentText())
        row.addWidget(self.game, 1)
        row.addWidget(self.loader, 1)
        col.addLayout(row)
        self.version = QComboBox()
        col.addWidget(QLabel("Version", objectName="section"))
        col.addWidget(self.version)
        self.preview = DependencyPreview(browser)
        self.preview.ready.connect(self.plan_ready)
        col.addWidget(self.preview)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = GlowButton("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.confirm = GlowButton("Download to server")
        self.confirm.setObjectName("primary")
        self.confirm.setEnabled(False)
        self.confirm.clicked.connect(self.accept)
        actions.addWidget(self.confirm)
        col.addLayout(actions)
        self.version.currentIndexChanged.connect(self.select_version)
        self.game.currentTextChanged.connect(self.schedule_reload)
        self.loader.currentTextChanged.connect(self.schedule_reload)
        QTimer.singleShot(0, self.reload)

    def schedule_reload(self, *_):
        self.generation += 1
        self.preview.generation += 1
        self.plan = None
        self.confirm.setEnabled(False)
        self.reload_timer.start()

    def filters(self):
        loader = self.loader.currentText()
        return self.game.currentText().strip(), "" if loader == "Any" else loader

    def reload(self, *_):
        self.generation += 1
        generation = self.generation
        self.preview.generation += 1
        self.plan = None
        self.confirm.setEnabled(False)
        self.files = []
        self.preview.generation += 1
        self.version.blockSignals(True)
        self.version.clear()
        self.version.addItem("Loading…")
        self.version.blockSignals(False)
        game, loader = self.filters()
        adapter, kind, _, _ = self.browser.context
        def done(files):
            if generation != self.generation: return
            self.files = files
            self.version.blockSignals(True)
            self.version.clear()
            for file in files: self.version.addItem(file.name)
            if self.initial:
                index = next((i for i, f in enumerate(files) if f.version_id == self.initial.version_id), 0)
                self.version.setCurrentIndex(index)
                self.initial = None
            self.version.blockSignals(False)
            if files: self.select_version(self.version.currentIndex())
            else:
                self.version.addItem("No compatible versions")
                self.preview.list.clear()
        def fail(error):
            if generation == self.generation:
                self.version.clear()
                self.version.addItem(error)
        self.browser.background(lambda: adapter.files(self.project, kind, game, loader), done, fail)

    def select_version(self, index):
        if not 0 <= index < len(self.files): return
        game, loader = self.filters()
        self.preview.load(self.project, self.files[index], game, loader)

    def plan_ready(self, plan):
        self.plan = plan
        self.confirm.setEnabled(bool(plan))

    def reject(self):
        self.generation += 1
        self.preview.generation += 1
        super().reject()

