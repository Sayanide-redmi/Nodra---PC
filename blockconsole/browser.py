"""Asynchronous illustrated content browser."""
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
                               QMessageBox, QInputDialog, QProgressBar, QCompleter)
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from .theme import GlowButton
from .cards import CardGrid
from .providers import Modrinth, CurseForge
from .project_view import ProjectOverlay
from .motion import toast
from .dependencies import resolve, fetch_plan, commit_plan


def fetch_image(url):
    if urlparse(url).scheme != "https": return url, None
    try:
        with urlopen(Request(url, headers={"User-Agent": "BlockConsole/4.0"}), timeout=8) as response:
            data = response.read(8 * 1024 * 1024 + 1)
        return url, data if len(data) <= 8 * 1024 * 1024 else None
    except (OSError, ValueError):
        return url, None


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = Signals()

    def run(self):
        try:
            result = self.fn()
        except Exception as exc:
            try: self.signals.failed.emit(str(exc))
            except RuntimeError: pass
        else:
            try: self.signals.done.emit(result)
            except RuntimeError: pass


def button(text, fn, primary=False):
    b = GlowButton(text)
    from .widgets import icon
    symbols = {"Download":"download", "Upload":"upload", "Refresh":"refresh", "Start":"play",
               "Copy":"copy", "New folder":"folder", "New file":"file", "Search":"search"}
    if text in symbols: b.setIcon(icon(symbols[text], "#b9a8da"))
    if primary: b.setObjectName("primary")
    b.clicked.connect(fn)
    return b


class Browser(QWidget):
    completed = Signal(object)
    failed = Signal(object)
    image_done = Signal(object)

    def __init__(self, profile, running, changed):
        super().__init__()
        self.setObjectName("solidPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.profile, self.running, self.changed = profile, running, changed
        self.pool = QThreadPool.globalInstance()
        self.image_pool = QThreadPool(self)
        self.image_pool.setMaxThreadCount(4)
        self.image_jobs = {}
        self.image_waiters = {}
        self.image_cache = {}
        self.jobs = set()
        self.projects = []
        self.context = None
        self.overlay = None
        self.project_history = []
        self.project_history_index = -1
        self.page = 0
        self.page_count = 1
        self.total_projects = 0
        self.busy = False
        self.can_install = lambda: True
        self.loaded_once = False
        self.completed.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self.failed.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self.image_done.connect(self.image_loaded, Qt.ConnectionType.QueuedConnection)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)
        layout.addWidget(QLabel("Content browser", objectName="title"))
        layout.addWidget(QLabel("Browse projects and open a card for its description and versions.", objectName="muted"))
        row = QHBoxLayout()
        self.provider = QComboBox()
        self.provider.addItems(["Modrinth", "CurseForge"])
        self.kind = QComboBox()
        for title, value in (("Mods", "mod"), ("Plugins", "plugin"), ("Resource Packs", "resourcepack"),
                             ("Shaders", "shader"), ("Data Packs", "datapack"), ("Modpacks", "modpack")):
            self.kind.addItem(title, value)
        self.game = QComboBox()
        self.game.setEditable(True)
        self.game.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.game.addItem("1.21.11")
        self.game.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.game.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.game.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.loader = QComboBox()
        self.loader.addItems(["Fabric", "Quilt", "Forge", "NeoForge", "Paper", "Velocity", "Any"])
        self.environment = QComboBox()
        self.environment.addItems(["Any", "Client", "Server"])
        self.provider.currentTextChanged.connect(self.provider_changed)
        for combo in (self.provider, self.kind, self.game, self.loader, self.environment):
            combo.setMinimumContentsLength(6)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for w in (QLabel("Source"), self.provider, QLabel("Type"), self.kind): row.addWidget(w)
        row.addStretch()
        layout.addLayout(row)
        filters = QHBoxLayout()
        for w in (QLabel("Game version"), self.game, QLabel("Loader"), self.loader,
                  QLabel("Environment"), self.environment): filters.addWidget(w)
        filters.addStretch()
        layout.addLayout(filters)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.hide()
        search = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Search projects…")
        self.query.returnPressed.connect(self.search)
        search.addWidget(self.query, 1)
        self.search_button = button("Search", self.search, True)
        search.addWidget(self.search_button)
        layout.addLayout(search)
        options = QHBoxLayout()
        options.addWidget(QLabel("Sort"))
        self.sort = QComboBox()
        self.sort.addItems(["Relevance", "Downloads", "Recently updated"])
        options.addWidget(self.sort)
        options.addStretch()
        options.addWidget(QLabel("Layout"))
        self.mode = QComboBox()
        self.mode.addItems(["List", "Gallery"])
        options.addWidget(self.mode)
        layout.addLayout(options)
        self.mode.currentTextChanged.connect(self.change_mode)
        self.sort.currentTextChanged.connect(lambda _: self.search() if self.loaded_once else None)
        self.results = CardGrid()
        self.results.selected.connect(self.open_project)
        self.results.versions.connect(lambda project: self.open_project(project, True))
        self.results.setMinimumHeight(80)
        layout.addWidget(self.results, 1)
        pagination = QHBoxLayout()
        pagination.addStretch()
        self.page_label = QLabel("Page 1 of 1")
        self.page_label.setObjectName("muted")
        pagination.addWidget(self.page_label)
        self.previous_page = button("‹  Previous", lambda: self.search(self.page - 1))
        self.next_page = button("Next  ›", lambda: self.search(self.page + 1), True)
        pagination.addWidget(self.previous_page)
        pagination.addWidget(self.next_page)
        layout.addLayout(pagination)
        self.status = QLabel("Search to browse the catalog.")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.hide()
        layout.addWidget(self.progress)

    def provider_changed(self, name):
        self.environment.setEnabled(name == "Modrinth")
        self.environment.setToolTip("" if name == "Modrinth" else "CurseForge does not provide environment filters.")
        if name != "Modrinth": self.environment.setCurrentText("Any")

    def background(self, fn, done, failure):
        job = Job(fn)
        self.jobs.add(job)
        def finish(value):
            self.jobs.discard(job)
            done(value)
        def fail(error):
            self.jobs.discard(job)
            failure(error)
        job.signals.done.connect(lambda value: self.completed.emit((finish, value)))
        job.signals.failed.connect(lambda error: self.failed.emit((fail, error)))
        self.pool.start(job)

    def change_mode(self, mode):
        self.results.set_mode(mode)
        if mode == "Gallery":
            for card in self.results.cards:
                self.load_image(card.project.cover, card, "cover")

    def showEvent(self, event):
        super().showEvent(event)
        if not self.loaded_once:
            self.loaded_once = True
            from .provision import releases
            def versions(items):
                current = self.game.currentText()
                self.game.clear()
                self.game.addItems(items)
                self.game.setCurrentText(current)
            self.background(releases, versions, lambda _: None)
            QTimer.singleShot(0, self.search)

    def adapter(self):
        return Modrinth() if self.provider.currentText() == "Modrinth" else CurseForge(self.key.text())

    def task(self, fn, callback, message, failure=None):
        self.busy = True
        self.progress.show()
        self.status.setText(message)
        self.search_button.setEnabled(False)
        job = Job(fn)
        self.jobs.add(job)
        def finish(result):
            self.jobs.discard(job)
            self.busy = False
            self.progress.hide()
            self.search_button.setEnabled(True)
            self.status.setText(f"{len(self.projects)} projects shown.")
            try: callback(result)
            except (OSError, ValueError, RuntimeError) as exc:
                self.status.setText(str(exc))
                QMessageBox.warning(self, "Action failed", str(exc))
        def fail(error):
            self.jobs.discard(job)
            self.busy = False
            self.progress.hide()
            self.search_button.setEnabled(True)
            self.status.setText(error)
            if "HTTP 401" in error or "HTTP 403" in error:
                self.key.clear()
            if failure: failure(error)
            if self.isVisible(): self.notify(error)
        job.signals.done.connect(lambda value: self.completed.emit((finish, value)))
        job.signals.failed.connect(lambda error: self.failed.emit((fail, error)))
        self.pool.start(job)

    @Slot(object)
    def _deliver(self, pair):
        pair[0](pair[1])

    def search(self, page=0):
        if self.busy: return
        if self.provider.currentText() == "CurseForge" and not self.key.text():
            key, ok = QInputDialog.getText(self, "CurseForge", "API key (this session only)",
                                           QLineEdit.EchoMode.Password)
            if not ok or not key.strip(): return
            self.key.setText(key.strip())
        try: adapter = self.adapter()
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        args = (self.query.text().strip(), self.kind.currentData(), self.game.currentText().strip(),
                "" if self.loader.currentText() == "Any" else self.loader.currentText())
        self.page = max(0, int(page))
        self.context = (adapter, args[1], args[2], args[3])
        self.image_waiters.clear()
        self.results.set_projects([])
        def done(result):
            items, self.page_count, self.total_projects = result
            self.projects = items
            self.results.set_projects(items)
            for card in self.results.cards:
                if self.results.mode == "Gallery": self.load_image(card.project.cover, card, "cover")
                self.load_image(card.project.icon, card, "icon")
            self.status.setText(f"Showing {len(items)} of {self.total_projects} projects.")
            self.update_pagination()
        sort = self.sort.currentText()
        environment = self.environment.currentText()
        self.update_pagination()
        self.previous_page.setEnabled(False)
        self.next_page.setEnabled(False)
        self.task(lambda: adapter.search_page(*args, sort, environment, self.page), done, "Searching…",
                  lambda _: self.update_pagination())

    def update_pagination(self):
        self.page_label.setText(f"Page {self.page + 1} of {self.page_count}  ·  {self.total_projects} results")
        self.previous_page.setEnabled(not self.busy and self.page > 0)
        self.next_page.setEnabled(not self.busy and self.page + 1 < self.page_count)

    def open_project(self, project, versions=False, history=True):
        if self.busy or not self.context: return
        if history:
            del self.project_history[self.project_history_index + 1:]
            if not self.project_history or self.project_history[-1][0].id != project.id:
                self.project_history.append((project, versions))
                self.project_history_index = len(self.project_history) - 1
            else:
                self.project_history[-1] = (project, versions)
        if self.overlay: self.overlay.close_overlay()
        overlay = ProjectOverlay(self, project, self.results.card_for(project))
        self.overlay = overlay
        adapter = self.context[0]
        def done(details):
            if self.overlay is not overlay: return
            overlay.set_details(details)
            self.status.setText(f"{len(self.projects)} projects shown.")
            if overlay.want_versions: self.ensure_versions(overlay)
        def fail(error):
            if self.overlay is not overlay: return
            overlay.description.setPlainText("Could not load the description.\n" + error)
            overlay.compat.setText("Unavailable")
            if overlay.want_versions: self.ensure_versions(overlay)
        overlay.want_versions = versions
        self.task(lambda: adapter.details(project), done, "Loading project details…", fail)
        if versions: overlay.show_versions()

    def navigate_project(self, delta):
        target = self.project_history_index + delta
        if not 0 <= target < len(self.project_history):
            return
        self.project_history_index = target
        project, versions = self.project_history[target]
        self.open_project(project, versions, history=False)

    def ensure_versions(self, overlay):
        if self.busy or overlay.versions_loaded or not self.context: return
        adapter, kind, game, loader = self.context
        overlay.version_info.setText("Loading compatible versions…")
        def done(files):
            if self.overlay is overlay: overlay.set_versions(files)
        def fail(error):
            if self.overlay is overlay: overlay.version_info.setText(error)
        self.task(lambda: adapter.files(overlay.project, kind, game, loader), done, "Loading versions…", fail)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.overlay: self.overlay.setGeometry(self.overlay.parentWidget().rect())

    def set_kind(self, value):
        index = self.kind.findData(value)
        if index >= 0: self.kind.setCurrentIndex(index)

    def notify(self, message):
        toast(self.window(), message)

    def plan(self, project, file, game, loader, done, failure):
        p = self.profile()
        if not p or not self.context:
            failure("Select a server profile first.")
            return
        adapter, kind, _, _ = self.context
        provider = type(adapter).__name__
        self.background(lambda: resolve(adapter, provider, project, file, kind, game, loader, p.folder), done, failure)

    def install_plan(self, plan, game, loader):
        if self.busy or not self.can_install(): return
        p = self.profile()
        if not p or not self.context:
            self.notify("Select a server profile first.")
            return
        adapter, kind, _, _ = self.context
        folder, provider = p.folder, type(adapter).__name__
        def done(payload):
            commit_plan(folder, kind, provider, payload, self.running(folder))
            if self.overlay: self.overlay.close_overlay()
            from .notifications import notify
            notify(self.window(), "Installation complete", "Selected file and dependencies installed or queued.")
            self.changed()
        self.task(lambda: fetch_plan(plan), done, "Downloading selected file and dependencies…")

    def load_image(self, url, cover, role):
        if not url: return
        if url in self.image_cache:
            pixmap = self.image_cache[url]
            if pixmap is not None: cover.set_image(role, pixmap)
            return
        self.image_waiters.setdefault(url, []).append((cover, role))
        if url in self.image_jobs: return
        job = Job(lambda: fetch_image(url))
        self.image_jobs[url] = job
        job.signals.done.connect(self.image_done.emit)
        job.signals.failed.connect(lambda _: self.image_done.emit((url, None)))
        self.image_pool.start(job)

    @Slot(object)
    def image_loaded(self, result):
        url, data = result
        self.image_jobs.pop(url, None)
        pixmap = QPixmap()
        if not data or not pixmap.loadFromData(data): pixmap = None
        elif pixmap.width() > 720 or pixmap.height() > 720:
            pixmap = pixmap.scaled(720, 720, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
        if len(self.image_cache) >= 200: self.image_cache.pop(next(iter(self.image_cache)))
        self.image_cache[url] = pixmap
        if pixmap is not None and self.overlay and self.overlay.project.icon == url:
            self.overlay.logo.set_image("icon", pixmap)
        for cover, role in self.image_waiters.pop(url, []):
            if pixmap is not None:
                try: cover.set_image(role, pixmap)
                except RuntimeError: pass

    def cancel_queued_images(self):
        self.image_pool.clear()

