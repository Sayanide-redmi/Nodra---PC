"""Expanded project view shown above the catalog."""
from PySide6.QtCore import Qt, QUrl, QRect, QParallelAnimationGroup, QPropertyAnimation, QEasingCurve, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QDesktopServices, QShortcut, QKeySequence
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextBrowser, QTabWidget, QListWidget, QListWidgetItem, QSplitter, QScrollArea, QLineEdit)
from .cards import Cover, compact_count
from .theme import GlowButton, theme_color
from .motion import reveal
from .badges import badges, age
from .downloads import DownloadDialog, DependencyPreview
from .richtext import ReadmeBrowser
from .gallery import GalleryPage




from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline, workspace, blurred_snapshot

class ProjectOverlay(QWidget):
    def __init__(self, browser, project, anchor=None):
        host = workspace(browser) or browser
        snapshot = blurred_snapshot(host)
        super().__init__(host)
        self.backdrop = snapshot
        self.backdrop_opacity = 1.0
        self.browser, self.project = browser, project
        self.anchor = anchor
        self.details_loaded = False
        self.versions_loaded = False
        self.want_versions = False
        self.files = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.escape.activated.connect(self.close_overlay)
        self.setGeometry(host.rect())
        host.installEventFilter(self)
        self.panel = QFrame(self)
        self.panel.setObjectName("projectOverlay")
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        header = QHBoxLayout()
        self.logo = Cover(project, True)
        card = browser.results.card_for(project)
        if card and not card.logo.icon.isNull():
            self.logo.set_image("icon", card.logo.icon)
        header.addWidget(self.logo)
        titlecol = QVBoxLayout()
        title = QLabel(project.title, objectName="title")
        title.setTextFormat(Qt.TextFormat.PlainText)
        titlecol.addWidget(title)
        subtitle = QLabel(project.description, objectName="muted")
        subtitle.setTextFormat(Qt.TextFormat.PlainText)
        subtitle.setWordWrap(True)
        titlecol.addWidget(subtitle)
        titlecol.addWidget(QLabel((project.author or "Unknown author") + "  ·  ↓ " + compact_count(project.downloads), objectName="muted"))
        header.addLayout(titlecol, 1)
        self.download_button = GlowButton("Download")
        self.download_button.setObjectName("primary")
        self.download_button.clicked.connect(self.download_dialog)
        header.addWidget(self.download_button)
        close = GlowButton("Close")
        close.clicked.connect(self.close_overlay)
        header.addWidget(close)
        layout.addLayout(header)
        self.tabs = QTabWidget()
        self.description = ReadmeBrowser()
        self.description.document().setDefaultStyleSheet("a { font-style: italic; color: " + theme_color("#bca4ef") + "; }")
        self.description.setOpenLinks(False)
        self.description.anchorClicked.connect(self.open_link)
        self.description.setPlainText("Loading project description…")
        self.tabs.addTab(self.description, "Description")
        versions = self.versions_page = QWidget()
        v = QVBoxLayout(versions)
        self.version_search = QLineEdit()
        self.version_search.setPlaceholderText("Search versions…")
        self.version_search.textChanged.connect(self.filter_versions)
        v.addWidget(self.version_search)
        self.version_list = QListWidget()
        self.version_list.setObjectName("versionList")
        self.version_list.currentRowChanged.connect(self.version_selected)
        v.addWidget(self.version_list, 1)
        self.version_info = QLabel("Choose a compatible version.", objectName="muted")
        self.version_info.setWordWrap(True)
        v.addWidget(self.version_info)
        self.preview = DependencyPreview(browser)
        v.addWidget(self.preview)
        self.tabs.addTab(versions, "Versions")
        self.changelog = ReadmeBrowser()
        self.changelog.setOpenLinks(False)
        self.changelog.anchorClicked.connect(self.open_link)
        self.changelog.setPlainText("Select a version in the Versions tab.")
        self.tabs.addTab(self.changelog, "Changelog")
        self.tabs.currentChanged.connect(self.tab_changed)
        body = QSplitter(Qt.Orientation.Horizontal)
        body.addWidget(self.tabs)
        side = QFrame()
        side.setObjectName("detailAside")
        scol = QVBoxLayout(side)
        scol.addWidget(QLabel("Compatibility", objectName="cardTitle"))
        self.compat = QLabel("Loading…", objectName="muted")
        self.compat.setWordWrap(True)
        scol.addWidget(self.compat)
        self.badge_area = QWidget()
        self.badge_layout = QVBoxLayout(self.badge_area)
        self.badge_layout.setContentsMargins(0, 0, 0, 0)
        scol.addWidget(self.badge_area)
        scol.addSpacing(12)
        self.link = GlowButton("Open project page")
        self.link.setEnabled(bool(project.url))
        self.link.clicked.connect(lambda: self.open_link(QUrl(project.url)))
        scol.addWidget(self.link)
        scol.addStretch()
        side_scroll = QScrollArea()
        side_scroll.setWidgetResizable(True)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        side_scroll.setWidget(side)
        side_scroll.setMinimumWidth(195)
        body.addWidget(side_scroll)
        body.setStretchFactor(0, 4)
        body.setStretchFactor(1, 1)
        body.setSizes([560, 180])
        layout.addWidget(body, 1)
        self.show()
        self.raise_()
        self.setFocus()
        self.animate_open()

    def target_rect(self):
        w, h = self.width(), self.height()
        width = min(1000, max(420, w-32), w)
        height = min(680, max(300, h-28), h)
        return QRect((w-width)//2, (h-height)//2, width, height)

    def animate_open(self):
        end = self.target_rect()
        start = end.adjusted(14, 12, -14, -12)
        if self.anchor:
            point = self.mapFromGlobal(self.anchor.mapToGlobal(self.anchor.rect().center()))
            start = QRect(point.x()-end.width()//3, point.y()-30, end.width()*2//3, 60)
        reveal(self.panel, start, end, 280)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "panel"):
            group = getattr(self.panel, "_reveal", None)
            if group: group.stop()
            self.panel.setGeometry(self.target_rect())

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
        return False

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(self.backdrop_opacity)
        if not self.backdrop.isNull(): p.drawPixmap(self.rect(), self.backdrop)
        p.fillRect(self.rect(), QColor(12, 10, 22, 115))

    def mousePressEvent(self, event):
        if not self.panel.geometry().contains(event.position().toPoint()):
            self.close_overlay()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape: self.close_overlay()
        else: super().keyPressEvent(event)

    def close_overlay(self):
        if getattr(self, "_closing", False): return
        self._closing = True
        group = getattr(self.panel, "_reveal", None)
        if group: group.stop()
        closing = QParallelAnimationGroup(self)
        fade = QPropertyAnimation(self.panel.graphicsEffect(), b"opacity", closing)
        fade.setDuration(150)
        fade.setStartValue(self.panel.graphicsEffect().opacity())
        fade.setEndValue(0.0)
        slide = QPropertyAnimation(self.panel, b"geometry", closing)
        slide.setDuration(150)
        slide.setStartValue(self.panel.geometry())
        slide.setEndValue(self.panel.geometry().translated(0, 10))
        for animation in (fade, slide):
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            closing.addAnimation(animation)
        backdrop_fade = QVariantAnimation(closing)
        backdrop_fade.setDuration(180)
        backdrop_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        backdrop_fade.setStartValue(self.backdrop_opacity)
        backdrop_fade.setEndValue(0.0)
        backdrop_fade.valueChanged.connect(self.set_backdrop_opacity)
        closing.addAnimation(backdrop_fade)
        def finish():
            self.hide()
            if self.browser.overlay is self: self.browser.overlay = None
            self.deleteLater()
        closing.finished.connect(finish)
        self._closing_animation = closing
        closing.start()

    def set_backdrop_opacity(self, value):
        self.backdrop_opacity = float(value)
        self.update()

    def open_link(self, url):
        if url.scheme().lower() in ("https", "http"):
            QDesktopServices.openUrl(url)

    def set_details(self, details):
        self.details_loaded = True
        self.description.set_description(details.body, details.html, self.project.url)
        if details.gallery:
            self.gallery_page = GalleryPage(details.gallery)
            self.tabs.insertTab(1, self.gallery_page, "Gallery")
        self.compat.setText("Minecraft: Java Edition")
        groups = []
        if details.versions:
            import re
            groups.append(("Game versions", list(dict.fromkeys(
                re.sub(r"^(\d+\.\d+)(?:\.\d+)?$", r"\1.x", x) for x in reversed(details.versions)))[:16], False))
        if details.loaders: groups.append(("Platforms", details.loaders, True))
        if details.categories: groups.append(("Categories", tuple(x.title() for x in details.categories), False))
        env = []
        if details.client in ("required", "optional"): env.append("Client-side")
        if details.server in ("required", "optional"): env.append("Server-side")
        if len(env) == 2: env.append("Client and server")
        if env: groups.append(("Environment", env, False))
        for title, values, loader in groups:
            self.badge_layout.addWidget(QLabel(title, objectName="muted"))
            self.badge_layout.addWidget(badges([(x, loader) for x in values], 180))
        if details.followers: self.badge_layout.addWidget(QLabel("♡ " + compact_count(details.followers) + " followers", objectName="muted"))
        if details.updated: self.badge_layout.addWidget(QLabel("Updated " + age(details.updated), objectName="muted"))

    def show_versions(self):
        self.want_versions = True
        self.tabs.setCurrentWidget(self.versions_page)
        self.browser.ensure_versions(self)

    def tab_changed(self, index):
        if self.tabs.widget(index) in (self.versions_page, self.changelog):
            self.want_versions = True
            self.browser.ensure_versions(self)
        if self.tabs.widget(index) is self.changelog: self.load_changelog()

    def load_changelog(self):
        index = self.version_list.currentRow()
        if not 0 <= index < len(self.files) or not self.browser.context: return
        file = self.files[index]
        adapter = self.browser.context[0]
        self.changelog.setPlainText("Loading changelog…")
        def done(body):
            if self.browser.overlay is not self: return
            self.changelog.set_description(body, type(adapter).__name__ == "CurseForge", self.project.url)
        self.browser.background(lambda: adapter.changelog(file), done,
            lambda error: self.changelog.setPlainText(error))

    def set_versions(self, files):
        self.versions_loaded = True
        self.files = files
        self.version_list.clear()
        for file in files:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, file)
            from PySide6.QtCore import QSize
            item.setSizeHint(QSize(0, 70))
            self.version_list.addItem(item)
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(8, 3, 8, 3)
            labels = QVBoxLayout()
            labels.setSpacing(1)
            labels.addWidget(QLabel(file.name, objectName="cardTitle"))
            tags = [(x, True) for x in file.loaders[:2]]
            tags += [(x, False) for x in file.game_versions[:2]]
            labels.addWidget(badges(tags, 380))
            layout.addLayout(labels, 1)
            meta = QVBoxLayout()
            meta.addWidget(QLabel(age(file.published) or file.channel.title(), objectName="muted"))
            meta.addWidget(QLabel("↓ " + compact_count(file.downloads), objectName="muted"))
            layout.addLayout(meta)
            btn = GlowButton("Download")
            from .widgets import icon
            btn.setIcon(icon("download"))
            btn.clicked.connect(lambda checked=False, f=file: self.download_dialog(f))
            layout.addWidget(btn)
            self.version_list.setItemWidget(item, row)
        if files: self.version_list.setCurrentRow(0)
        else: self.version_info.setText("No matching versions found for the selected filters.")
        if self.tabs.currentWidget() is self.changelog and files: self.load_changelog()

    def version_selected(self, index):
        valid = 0 <= index < len(self.files)
        if valid and self.browser.context:
            _, _, game, loader = self.browser.context
            self.version_info.setText("Dependencies are checked before downloading.")
            self.preview.load(self.project, self.files[index], game, loader)

    def filter_versions(self, query):
        for i in range(self.version_list.count()):
            item = self.version_list.item(i)
            file = item.data(Qt.ItemDataRole.UserRole)
            item.setHidden(query.casefold() not in (file.name + " " + file.filename).casefold())

    def download_dialog(self, file=None):
        dialog = DownloadDialog(self.browser, self.project, file)
        if exec_inline(dialog) and dialog.plan:
            self.browser.install_plan(dialog.plan, *dialog.filters())

    def install(self):
        index = self.version_list.currentRow()
        if 0 <= index < len(self.files): self.download_dialog(self.files[index])

