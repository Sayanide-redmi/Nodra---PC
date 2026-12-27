"""BlockConsole desktop application."""
from collections import deque
from dataclasses import replace
from pathlib import Path
import html
import queue
import re
import sys

from PySide6.QtCore import Qt, QTimer, Signal, QEvent, QThreadPool, QPropertyAnimation, QEasingCurve, QObject, QVariantAnimation, QParallelAnimationGroup, QRectF
from PySide6.QtGui import QTextCursor, QTextCharFormat, QColor, QPainter, QRadialGradient, QPen, QLinearGradient, QPainterPath, QPixmap, QPalette
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QListWidget, QListWidgetItem, QTabWidget, QTextEdit, QLineEdit, QComboBox,
    QFileDialog, QMessageBox, QDialog, QFormLayout, QSpinBox, QDialogButtonBox, QScrollArea,
    QCheckBox, QStackedWidget, QButtonGroup, QStyle, QStyleOptionButton)
from .profiles import Profile, Store, is_paper, is_plugin_server
from .processes import ServerProcess
from .connections import local_addresses, server_port, join_address
from .networking import launch_agent, tunnel_autostart
from .storage import list_mods, request_mod, apply_changes, apply_appearance
from .theme import STYLE, Pulse, apply_theme, current_accent, current_secondary_accent, theme_color
from .typography import load_fonts
from .interaction import SmoothInteraction, SlidingHighlight, MouseButtonNavigation
from .databases import DatabasePage
from .motion import AmbientRoot, AnimatedStack, RoundedPopups
from .browser import Browser, button
from .wizard import CreateWizard
from .file_browser import FileBrowser
from .widgets import ThemedIconLabel, icon, Toggle, CompactCheckbox, ThemedSpinBox
from .dashboard import Dashboard
from .server_controls import ServerControl
from .server_picker import ServerPicker
from .advanced import Advanced, Preferences
from .server_settings import ServerSettings
from .notifications import notify
from .chrome import ChromeShell
from .branding import APP_NAME, app_icon
from .maintenance import ResetDialog, trash_server, restore_server, reset_server_folder
from .browser import Job
from .inline_dialogs import InputDialog, exec_inline


def label(text, name=""):
    w = QLabel(text)
    if name: w.setObjectName(name)
    return w


def clean_line(line):
    line = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line).strip()
    if not line or re.search(r"/(?:WARN|ERROR|DEBUG|TRACE|FATAL)\]", line, re.I):
        return None
    match = re.search(r"\[(?:Server thread|ServerMain|main)/INFO\]:\s*(.*)", line, re.I)
    if match:
        msg = match.group(1)
        if re.search(r"^(Starting|Done \(|Preparing|Loading properties|Stopping|Saving players|Saving worlds|.* joined the game|.* left the game)", msg, re.I):
            return msg
        return None
    if line.startswith("---"): return line
    return None


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class ProfileDialog(QDialog):
    def __init__(self, profile, parent):
        super().__init__(parent)
        self.profile = profile
        self.result_profile = None
        self.setWindowTitle("Edit server profile")
        layout = QFormLayout(self)
        self.name = QLineEdit(profile.name)
        self.description = QLineEdit(profile.description)
        self.jar = QLineEdit(profile.jar)
        if profile.launch_args:
            self.jar.setText("Managed by loader")
            self.jar.setEnabled(False)
        self.java = QLineEdit(profile.java)
        self.loader = QComboBox()
        loaders = ["Auto", "Vanilla", "Fabric", "Paper", "Quilt", "Forge", "NeoForge"]
        if profile.loader == "Velocity": loaders.append("Velocity")
        self.loader.addItems(loaders)
        self.loader.setCurrentText(profile.loader or ("Paper" if is_paper(profile) else "Auto"))
        self.minimum = ThemedSpinBox()
        self.maximum = ThemedSpinBox()
        for w, v in ((self.minimum, profile.min_gb), (self.maximum, profile.max_gb)):
            w.setRange(1, 256)
            w.setValue(v)
        for title, w in (("Name", self.name), ("Description", self.description), ("Loader", self.loader), ("JAR filename", self.jar), ("Java executable", self.java),
                         ("Minimum RAM (GB)", self.minimum), ("Maximum RAM (GB)", self.maximum)):
            layout.addRow(title, w)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save(self):
        p = replace(self.profile, name=self.name.text().strip(), description=self.description.text().strip(),
                    jar=self.profile.jar if self.profile.launch_args else self.jar.text().strip(),
                    java=self.java.text().strip(), min_gb=self.minimum.value(), max_gb=self.maximum.value(),
                    loader="" if self.loader.currentText() == "Auto" else self.loader.currentText())
        try: p.validate()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Invalid profile", str(exc))
            return
        self.result_profile = p
        self.accept()


class SidebarDock(QFrame):
    """Bottom navigation dock with a clipped, pointer-following accent glow."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover = False
        self._point = None
        self.setObjectName("sidebarDock")
        self.setMouseTracking(True)

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        self._point = event.position().toPoint()
        self._hover = True
        self.update()
        super().mouseMoveEvent(event)

    def set_glow(self, point=None):
        self._hover = point is not None
        if point is not None:
            self._point = point
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(self.rect())
        from .theme import current_accent
        accent = current_accent()
        accent.setAlpha(48 if self._hover else 0)
        if self._hover:
            gradient = QRadialGradient(self._point or self.rect().center(), 64)
            gradient.setColorAt(0, accent)
            accent.setAlpha(0)
            gradient.setColorAt(1, accent)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 12, 12)
        border = current_accent()
        border.setAlpha(85 if self._hover else 38)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 12, 12)
        painter.end()


class NavButton(QPushButton):
    """Navigation button with a locally painted, wipe-animated selected fill."""
    def __init__(self, title):
        super().__init__(title)
        self.gradient_progress = 0.0
        self.setObjectName("navButton")

    def set_gradient_progress(self, value):
        self.gradient_progress = max(0.0, min(1.0, float(value)))
        self.update()

    def paintEvent(self, event):
        if self.gradient_progress > 0.001:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            progress = self.gradient_progress
            area = self.rect().adjusted(0, 1, 0, -1)
            clip = QRectF(area.width() * (1.0 - progress), area.top(),
                          area.width() * progress, area.height())
            path = QPainterPath()
            path.addRoundedRect(QRectF(area), 9, 9)
            painter.setClipPath(path)
            primary = current_accent()
            secondary = current_secondary_accent()
            midpoint = QColor((primary.red() + secondary.red()) // 2,
                              (primary.green() + secondary.green()) // 2,
                              (primary.blue() + secondary.blue()) // 2)
            gradient = QLinearGradient(area.left(), 0, area.right(), 0)
            for stop, source, alpha in ((0.0, primary, 0), (0.25, primary, 36),
                                        (0.5, midpoint, 128), (0.75, secondary, 190),
                                        (1.0, secondary, 245)):
                color = QColor(source)
                color.setAlpha(alpha)
                gradient.setColorAt(stop, color)
            painter.fillRect(clip, gradient)
            painter.end()
        super().paintEvent(event)


class Navigation(QObject):
    currentChanged = Signal(int)

    def __init__(self, side):
        super().__init__(side.parentWidget())
        self.stack = AnimatedStack()
        self.side = side
        self.buttons = []
        self.indices = {}
        self.actions = {}
        self._selected_index = None
        self.selection_anim = None
        self.highlight = SlidingHighlight(side.parentWidget())
        self.hover_timer = QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.setInterval(45)
        self.hover_timer.timeout.connect(self.sync_highlight)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.stack.currentChanged.connect(self.changed)

    def addTab(self, page, title):
        index = self.stack.addWidget(page)
        self.indices[title] = index
        symbols = {"Dashboard":"dashboard", "Servers":"server", "Console":"console", "Mods":"box", "Plugins":"box",
                   "Discover":"search", "Appearance":"palette", "Files":"folder",
                   "Database":"database"}
        b = NavButton(title)
        b.installEventFilter(self)
        b.setIcon(icon(symbols.get(title, "file")))
        b.setCheckable(True)
        b.clicked.connect(lambda checked=False, i=index: self.setCurrentIndex(i))
        self.group.addButton(b, index)
        self.buttons.append(b)
        self.side.addWidget(b)
        if index == 0:
            b.setChecked(True)
            self._selected_index = index
            b.set_gradient_progress(1.0)
        return index

    def changed(self, index):
        if 0 <= index < len(self.buttons):
            old_index = self._selected_index
            if self.selection_anim:
                self.selection_anim.stop()
                self.selection_anim.deleteLater()
                self.selection_anim = None
            if old_index is not None and old_index != index:
                for button in self.buttons:
                    button.set_gradient_progress(0.0)
                old_button = self.buttons[old_index]
                new_button = self.buttons[index]
                old_button.set_gradient_progress(1.0)
                group = QParallelAnimationGroup(self)
                for target, start, end in ((old_button, 1.0, 0.0), (new_button, 0.0, 1.0)):
                    animation = QVariantAnimation(group)
                    animation.setDuration(245)
                    animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
                    animation.setStartValue(start)
                    animation.setEndValue(end)
                    animation.valueChanged.connect(target.set_gradient_progress)
                    group.addAnimation(animation)
                self.selection_anim = group
                def finish_selection(g=group):
                    if self.selection_anim is g:
                        self.selection_anim = None
                    g.deleteLater()
                group.finished.connect(finish_selection)
                group.start()
            else:
                for button in self.buttons:
                    button.set_gradient_progress(1.0 if button is self.buttons[index] else 0.0)
            self.buttons[index].setChecked(True)
            self._selected_index = index
            self.sync_highlight()
        self.currentChanged.emit(index)

    def sync_highlight(self):
        from PySide6.QtGui import QCursor
        appearance = self.buttons[self.index_of("Appearance")]
        if appearance.isVisible() and appearance.rect().contains(appearance.mapFromGlobal(QCursor.pos())):
            return
        for button in self.buttons:
            if button is appearance:
                continue
            if button.isVisible() and button.rect().contains(button.mapFromGlobal(QCursor.pos())):
                self.highlight.move_to(button)
                return
        index = self.stack.currentIndex()
        if 0 <= index < len(self.buttons) and self.buttons[index] is not appearance:
            self.highlight.move_to(self.buttons[index])

    def eventFilter(self, obj, event):
        if hasattr(self, "bottom_dock") and obj in (self.bottom_servers, self.buttons[self.index_of("Appearance")]):
            if event.type() == QEvent.Type.Enter:
                point = obj.mapTo(self.bottom_dock, obj.rect().center())
                self.bottom_dock.set_glow(point)
            elif event.type() == QEvent.Type.Leave:
                self.bottom_dock.set_glow(None)
            return False
        if event.type() == QEvent.Type.Enter:
            self.hover_timer.stop()
            self.highlight.move_to(obj)
        elif event.type() == QEvent.Type.Leave:
            # Crossing the gap between buttons should not jump back to the selected tab.
            self.hover_timer.start()
        elif event.type() == QEvent.Type.Show and obj.isChecked():
            self.hover_timer.start()
        return False

    def index_of(self, title): return self.indices[title]
    def arrange(self, main, bottom_action):
        for b in self.buttons: self.side.removeWidget(b)
        for title in main: self.side.addWidget(self.buttons[self.index_of(title)])
        self.side.addStretch()
        separator = QFrame()
        separator.setObjectName("divider")
        separator.setFrameShape(QFrame.Shape.HLine)
        self.side.addWidget(separator)
        servers = QPushButton("Servers")
        servers.setObjectName("navButton")
        servers.setIcon(icon("server"))
        servers.clicked.connect(bottom_action)
        servers.installEventFilter(self)
        self.side.addWidget(servers)
        self.actions["Servers"] = bottom_action
        dock = SidebarDock(self.side.parentWidget())
        dock_layout = QVBoxLayout(dock)
        dock_layout.setContentsMargins(5, 5, 5, 5)
        dock_layout.setSpacing(2)
        dock_layout.addWidget(servers)
        appearance = self.buttons[self.index_of("Appearance")]
        self.side.removeWidget(appearance)
        dock_layout.addWidget(appearance)
        self.side.addWidget(dock)
        self.bottom_dock = dock
        self.bottom_servers = servers

    def go(self, title):
        if title in self.actions: self.actions[title]()
        else: self.setCurrentIndex(self.index_of(title))
    def setCurrentIndex(self, index): self.stack.setCurrentIndex(index)
    def currentIndex(self): return self.stack.currentIndex()
    def setTabText(self, index, title): self.buttons[index].setText(title)


class Window(QMainWindow):
    maintenance_finished = Signal(object)

    def __init__(self, store=None):
        super().__init__()
        self.setObjectName("blockWindow")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("QMainWindow#blockWindow { background: transparent; }")
        self._pseudo_maximized = False
        self._restore_geometry = None
        self.setWindowTitle(APP_NAME)
        self.resize(1180, 760)
        self.setMinimumSize(880, 600)
        self.store = store or Store()
        self.profiles = []
        self.active = {}
        self.logs = {}
        self.events = queue.Queue()
        self.selected = None
        self.addresses = local_addresses()
        self.maintenance = {}
        self.maintenance_finished.connect(self.finish_maintenance, Qt.ConnectionType.QueuedConnection)
        self.checked_mods = set()
        self.loading_mods = False
        self.storage_error = False
        try: self.profiles = self.store.load()
        except (OSError, ValueError, TypeError) as exc:
            self.storage_error = True
            QMessageBox.warning(self, "Profiles unavailable", str(exc))
        self.prefs = Preferences()
        apply_theme(self.prefs.colors["accent"], self.prefs.colors.get("secondary"),
                    getattr(self.prefs, "theme_style", "solid"))
        self.setWindowIcon(app_icon(current_accent().name(), current_secondary_accent().name()))
        root = AmbientRoot()
        root.setObjectName("root")
        root.setStyleSheet("QWidget#root { background: transparent; }")
        self.chrome = ChromeShell(self, root)
        self.setCentralWidget(self.chrome)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(14)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(190)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(10, 14, 10, 14)
        side.setSpacing(5)
        brand = label(APP_NAME, "brand")
        brand.setToolTip("Network Operations & Deployment Runtime Administration")
        side.addWidget(brand)
        side.addWidget(label("Local workspace", "muted"))
        side.addSpacing(22)
        side.addWidget(label("WORKSPACE", "section"))
        self.tabs = Navigation(side)
        outer.addWidget(sidebar)
        self.servers = QListWidget(sidebar)
        self.servers.hide()
        self.servers.currentRowChanged.connect(self.select)
        panel = QFrame()
        panel.setObjectName("workspace")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(9)
        outer.addWidget(panel, 1)
        self.header = QWidget()
        header = QVBoxLayout(self.header)
        header.setContentsMargins(0, 0, 0, 5)
        top = QHBoxLayout()
        self.pulse = Pulse()
        top.addWidget(self.pulse)
        self.title = label("Select a server", "title")
        top.addWidget(self.title, 1)
        self.server_control = ServerControl(self)
        top.addWidget(self.server_control)
        header.addLayout(top)
        self.detail = label("", "muted")
        self.detail.setWordWrap(True)
        header.addWidget(self.detail)
        address = QHBoxLayout()
        address.addWidget(label("Join address", "section"))
        self.address = QComboBox()
        address.addWidget(self.address, 1)
        address.addWidget(button("Copy", self.copy_address))
        address.addWidget(button("Folder", self.open_folder))
        header.addLayout(address)
        layout.addWidget(self.header)
        layout.addWidget(self.tabs.stack, 1)
        self.dashboard = Dashboard(self)
        self.tabs.addTab(self.scroll_page(self.dashboard), "Dashboard")
        self.server_picker = None
        console_page = QWidget()
        cv = QVBoxLayout(console_page)
        cv.setContentsMargins(8, 8, 8, 8)
        self.console_tabs = QTabWidget()
        self.pretty = QTextEdit()
        self.raw = QTextEdit()
        for edit in (self.pretty, self.raw):
            edit.setReadOnly(True)
            edit.setFontFamily(QApplication.instance().property("monoFontFamily") or "Consolas")
            edit.setMinimumHeight(85)
            edit.document().setMaximumBlockCount(5000)
        self.console_tabs.addTab(self.pretty, "Highlights")
        self.console_tabs.addTab(self.raw, "Raw output")
        cv.addWidget(self.console_tabs, 1)
        command_row = QHBoxLayout()
        self.command = QLineEdit()
        self.command.setPlaceholderText("Enter a server command…")
        self.command.returnPressed.connect(self.send_command)
        command_row.addWidget(self.command, 1)
        command_row.addWidget(button("Send", self.send_command, True))
        command_row.addWidget(button("Clear", self.clear_console))
        cv.addLayout(command_row)
        self.tabs.addTab(console_page, "Console")
        mods_page = QWidget()
        ml = QVBoxLayout(mods_page)
        self.content_title = label("Installed mods", "title")
        ml.addWidget(self.content_title)
        hint = label("Changes made while running are applied after the server stops.", "muted")
        hint.setWordWrap(True)
        ml.addWidget(hint)
        self.mod_batch_bar = QWidget()
        batch = QHBoxLayout(self.mod_batch_bar)
        batch.setContentsMargins(6, 2, 6, 2)
        self.mod_batch_count = QLabel()
        batch.addWidget(self.mod_batch_count)
        batch.addStretch()
        batch.addWidget(button("Enable", lambda: self.mod_batch(True)))
        batch.addWidget(button("Disable", lambda: self.mod_batch(False)))
        batch.addWidget(button("Clear", self.clear_mod_selection))
        self.mod_batch_anim = QPropertyAnimation(self.mod_batch_bar, b"maximumHeight", self)
        self.mod_batch_anim.setDuration(180)
        self.mod_batch_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.mod_batch_bar.setMaximumHeight(0)
        self.mod_batch_bar.hide()
        ml.addWidget(self.mod_batch_bar)
        self.mods_scroll = QScrollArea()
        self.mods_scroll.setProperty("wheelPixels", 60)
        self.mods_scroll.setWidgetResizable(True)
        self.mods_widget = QWidget()
        self.mods_layout = QVBoxLayout(self.mods_widget)
        self.mods_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.mods_scroll.setWidget(self.mods_widget)
        ml.addWidget(self.mods_scroll, 1)
        ml.addWidget(button("Refresh content", self.refresh_mods))
        self.tabs.addTab(mods_page, "Mods")
        self.browser = Browser(self.current, self.folder_running, self.refresh_mods)
        self.tabs.addTab(self.browser, "Discover")
        self.appearance = self.dashboard.appearance
        self.files = FileBrowser(self.folder_running)
        self.browser.can_install = lambda: not self.files.busy and bool(self.current()) and self.current().id not in self.maintenance
        self.files.external_busy = lambda: self.browser.busy
        self.files.setMinimumHeight(420)
        self.tabs.addTab(self.scroll_page(self.files), "Files")
        self.advanced = Advanced(self, self.prefs)
        self.databases = DatabasePage(self.folder_running)
        self.tabs.addTab(self.databases, "Database")
        self.tabs.addTab(self.scroll_page(self.advanced), "Appearance")
        self.tabs.arrange(["Dashboard", "Console", "Files", "Discover", "Mods", "Database"], self.open_servers)
        self.mouse_navigation = MouseButtonNavigation(self)
        QApplication.instance().installEventFilter(self.mouse_navigation)
        tagline = label("Your servers. Your infrastructure. Your control.", "muted")
        tagline.setWordWrap(True)
        tagline.setStyleSheet("font-size:8pt; font-style:italic;")
        tagline.setToolTip("Network Operations & Deployment Runtime Administration")
        side.addWidget(tagline)
        side.addWidget(label("Nodra  ·  v15", "muted"))
        self.tabs.currentChanged.connect(lambda i: self.page_changed(i))
        self.header.hide()
        self.apply_console_theme()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.refresh_servers()

    @staticmethod
    def scroll_page(widget):
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.viewport().setObjectName("pageViewport")
        scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        widget.setObjectName("solidPage")
        widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(widget)
        return scroll

    def current(self):
        return next((p for p in self.profiles if p.id == self.selected), None)

    def profile_for(self, ident=None):
        if ident is None or isinstance(ident, bool): return self.current()
        return next((p for p in self.profiles if p.id == ident), None)

    def open_servers(self):
        if self.server_picker is not None: return
        picker = ServerPicker(self)
        self.server_picker = picker
        try: exec_inline(picker)
        finally:
            self.server_picker = None
            picker.deleteLater()
        if picker.choice:
            self.select_id(picker.choice)
            self.tabs.go("Dashboard")
        elif picker.action == "create": self.create_server()
        elif picker.action == "import": self.import_folder()

    def folder_running(self, folder):
        try:
            target = Path(folder).resolve()
        except OSError:
            return False
        for profile in self.profiles:
            try:
                same = Path(profile.folder).resolve() == target
            except OSError:
                same = False
            if same and (profile.id in self.active or profile.id in self.maintenance):
                return True
        return False

    def status(self, ident):
        proc = self.active.get(ident)
        if not proc: return "Stopped"
        if proc.stopping: return "Stopping"
        return "Running" if proc.ready else "Starting"

    def refresh_servers(self):
        self.servers.blockSignals(True)
        self.servers.clear()
        row = 0
        for i, p in enumerate(self.profiles):
            self.servers.addItem(p.name + "\n" + self.status(p.id))
            if p.id == self.selected: row = i
        if self.profiles: self.servers.setCurrentRow(row)
        self.servers.blockSignals(False)
        self.select(row if self.profiles else -1)

    def select_id(self, ident):
        row = next((i for i, p in enumerate(self.profiles) if p.id == ident), -1)
        if row >= 0:
            self.servers.setCurrentRow(row)
            self.dashboard.rebuild()

    def manage_server(self, ident):
        if not any(p.id == ident for p in self.profiles): return
        self.select_id(ident)
        self.tabs.go("Console")

    def page_changed(self, index):
        self.header.setVisible(index != self.tabs.index_of("Dashboard"))
        if index == self.tabs.index_of("Dashboard"): self.dashboard.rebuild()

    def select(self, row):
        self.selected = self.profiles[row].id if 0 <= row < len(self.profiles) else None
        self.update_header()
        self.dashboard.settings.load_profile(self.current())
        plugin_server = is_plugin_server(self.current())
        self.tabs.setTabText(self.tabs.index_of("Mods"), "Plugins" if plugin_server else "Mods")
        if plugin_server:
            self.browser.set_kind("plugin")
            self.browser.loader.setCurrentText("Velocity" if self.current().loader == "Velocity" else "Paper")
        elif self.browser.kind.currentData() == "plugin":
            self.browser.set_kind("mod")
            self.browser.loader.setCurrentText("Any")
        self.dashboard.rebuild()
        self.render_console()
        self.refresh_mods()
        self.files.load(self.current())
        self.databases.load(self.current())
        try: self.appearance.load(self.current())
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.warning(self, "Appearance unavailable", str(exc))

    def update_header(self):
        p = self.current()
        state = self.status(p.id) if p else "Stopped"
        self.title.setText(p.name if p else "Select a server")
        self.detail.setText((f"{state}  ·  {p.min_gb}–{p.max_gb} GB RAM  ·  {p.folder}" +
                             (f"\n{p.description}" if p.description else "")) if p else "Import a server folder to begin.")
        self.address.setEnabled(bool(p))
        self.pulse.set_state(state)
        self.server_control.sync()
        self.address.blockSignals(True)
        self.address.clear()
        if p:
            port = server_port(p.folder)
            hosts = ["localhost"] if p.loader == "Velocity" else self.addresses + ["localhost"]
            addresses = ([p.join_address] if p.join_address else []) + [join_address(host, port) for host in hosts]
            self.address.addItems(list(dict.fromkeys(addresses)))
        self.address.blockSignals(False)

    def save_profiles(self, profiles):
        if self.storage_error: return False
        try: self.store.save(profiles)
        except OSError as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return False
        self.profiles = profiles
        return True

    def import_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose server folder")
        if not folder: return
        if any(Path(p.folder) == Path(folder).resolve() for p in self.profiles):
            QMessageBox.information(self, "Already imported", "This folder already has a profile.")
            return
        try: p = Profile.create(folder)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Import failed", str(exc))
            return
        if self.save_profiles(self.profiles + [p]):
            self.selected = p.id
            self.refresh_servers()
            notify(self, "Server imported", p.name)

    def create_server(self):
        wizard = CreateWizard(self)
        if not exec_inline(wizard) or not wizard.result_profile:
            return
        profile = wizard.result_profile
        if not self.save_profiles(self.profiles + [profile]):
            QMessageBox.warning(self, "Server created", "The folder was created but the profile could not be saved. Import it manually.\n" + profile.folder)
            return
        self.selected = profile.id
        self.refresh_servers()
        self.tabs.go("Dashboard")
        self.start_server()

    def maintenance_allowed(self, p):
        if not p: return False
        if p.id in self.active or p.id in self.maintenance or self.files.busy or self.browser.busy:
            QMessageBox.information(self, "Server busy", "Stop the server and wait for pending file operations to finish.")
            return False
        return True

    def delete_server(self):
        p = self.current()
        if not self.maintenance_allowed(p): return
        name, ok = QInputDialog.getText(self, "Delete server",
            f"Type {p.name} to move this server and its files to server trash.")
        if not ok: return
        if name != p.name:
            QMessageBox.information(self, "Name does not match", "The server name must match exactly.")
            return
        try:
            entry = trash_server(p, self.profiles)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Delete failed", str(exc))
            return
        if not self.save_profiles([x for x in self.profiles if x.id != p.id]):
            try: restore_server(entry)
            except OSError as exc:
                QMessageBox.warning(self, "Recovery required", f"Server remains in {entry}. {exc}")
            return
        self.selected = None
        self.refresh_servers()
        notify(self, "Server moved to trash", str(entry))

    def reset_server(self):
        p = self.current()
        if not self.maintenance_allowed(p): return
        dialog = ResetDialog(p, self)
        if not exec_inline(dialog) or not dialog.spec: return
        spec, profiles = dialog.spec, tuple(self.profiles)
        job = Job(lambda: reset_server_folder(p, spec, profiles))
        self.maintenance[p.id] = job
        job.signals.done.connect(lambda result, ident=p.id: self.maintenance_finished.emit((ident, True, result)))
        job.signals.failed.connect(lambda error, ident=p.id: self.maintenance_finished.emit((ident, False, error)))
        QThreadPool.globalInstance().start(job)
        notify(self, "Reset started", "The new installation is being prepared.")

    def finish_maintenance(self, result):
        ident, success, payload = result
        self.maintenance.pop(ident, None)
        if not success:
            QMessageBox.warning(self, "Reset failed", payload)
            return
        fresh, entry = payload
        if not self.save_profiles([fresh if x.id == ident else x for x in self.profiles]):
            from uuid import uuid4
            root = Path(fresh.folder)
            try:
                root.rename(root.with_name(".blockconsole-reset-recovery-" + uuid4().hex))
                restore_server(entry)
            except OSError as exc:
                QMessageBox.warning(self, "Recovery required", f"Old server is in {entry}. {exc}")
            return
        self.dashboard.settings.profile_id = None
        self.refresh_servers()
        self.select_id(ident)
        notify(self, "Server reset", f"Previous server saved in {entry}")

    def edit_profile(self):
        p = self.current()
        if not p or p.id in self.active or p.id in self.maintenance: return
        dialog = ProfileDialog(p, self)
        if exec_inline(dialog) and dialog.result_profile:
            if self.save_profiles([dialog.result_profile if x.id == p.id else x for x in self.profiles]):
                self.refresh_servers()
                notify(self, "Profile saved", dialog.result_profile.name)

    def remove_profile(self):
        p = self.current()
        if not p or p.id in self.active or p.id in self.maintenance: return
        if QMessageBox.question(self, "Remove profile", "Remove this profile? Server files stay untouched.") != QMessageBox.StandardButton.Yes:
            return
        if self.save_profiles([x for x in self.profiles if x.id != p.id]):
            self.selected = None
            self.refresh_servers()
            notify(self, "Profile removed", p.name + " · server files kept")

    def copy_address(self):
        address = self.address.currentText().strip()
        if not address or address == "—":
            return
        QApplication.clipboard().setText(address)
        notify(self, "Address copied", address)

    def open_folder(self):
        p = self.current()
        if p:
            import os
            try: os.startfile(p.folder)
            except OSError as exc: QMessageBox.warning(self, "Open folder failed", str(exc))

    def start_server(self, ident=None):
        p = self.profile_for(ident)
        if not p or p.id in self.active or p.id in self.maintenance: return
        if self.files.busy:
            QMessageBox.information(self, "File operation in progress", "Wait for the file operation to finish before starting a server.")
            return
        try:
            command = p.command()
            apply_changes(p.folder)
            apply_appearance(p.folder)
            proc = ServerProcess(p.id, self.events)
            proc.start(command, p.folder)
        except (OSError, ValueError, RuntimeError) as exc:
            if isinstance(exc, PermissionError) or getattr(exc, "winerror", None) == 32:
                self.append_log(p.id, "--- Start paused: server files are still in use. Content changes remain pending. ---\n")
                notify(self, "Server Files in Use", "Close the process using the file, then start again.", "error")
                QMessageBox.warning(self, "Server Files in Use",
                    "A server file is still in use. Nodra left the requested changes pending. Close the process using that file, then start again.")
            else:
                QMessageBox.warning(self, "Start Failed", str(exc))
            return
        self.active[p.id] = proc
        if tunnel_autostart(p):
            try:
                if launch_agent():
                    self.append_log(p.id, "--- Playit tunnel agent started automatically. ---\n")
            except (OSError, RuntimeError, ValueError) as exc:
                self.append_log(p.id, f"--- Playit auto-start failed: {exc}. Download or start the agent from Dashboard > Proxy & Tunnel. ---\n")
        self.timer.start(120)
        self.append_log(p.id, "--- Starting server ---\n")
        notify(self, "Server starting", p.name, "info")
        self.refresh_servers()

    def stop_server(self, ident=None):
        p = self.profile_for(ident)
        proc = self.active.get(p.id) if p else None
        if not proc: return
        try:
            if proc.stopping:
                proc.terminate()
                self.append_log(p.id, "--- Force Stop Requested. Ending the server and its child processes… ---\n")
            else:
                proc.stop()
                self.append_log(p.id, "--- Stop Requested. Waiting for the server and child processes to finish… ---\n")
            self.server_control.sync()
            self.dashboard.control.sync()
            if self.server_picker: self.server_picker.refresh(force=True)
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Stop failed", str(exc))
        self.refresh_servers()

    def send_command(self):
        p = self.current()
        proc = self.active.get(p.id) if p else None
        command = self.command.text().strip()
        if not proc or not command: return
        try:
            if command == "stop": self.stop_server()
            else: proc.send(command)
            self.command.clear()
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Command failed", str(exc))

    def refresh_mods(self):
        if not hasattr(self, "mods_layout"): return
        self.clear_mod_selection()
        p = self.current()
        kind = "plugin" if is_plugin_server(p) else "mod"
        self.content_title.setText("Installed plugins" if kind == "plugin" else "Installed mods")
        while self.mods_layout.count():
            item = self.mods_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        try:
            items = list_mods(p.folder, kind) if p else []
            if not items:
                self.mods_layout.addWidget(label("No installed " + kind + "s found.", "muted"))
            for name, active, desired in items:
                row = QWidget()
                layout = QHBoxLayout(row)
                layout.setContentsMargins(8, 5, 8, 5)
                check = CompactCheckbox()
                check.setAccessibleName("Select " + name)
                check.toggled.connect(lambda checked, n=name: self.mod_selection_changed(n, checked))
                layout.addWidget(check)
                mark = ThemedIconLabel("box", size=20)
                layout.addWidget(mark)
                details = QVBoxLayout()
                details.setSpacing(2)
                details.addWidget(label(name))
                if active != desired:
                    pending_row = QHBoxLayout()
                    pending_row.addWidget(ThemedIconLabel("refresh", size=13))
                    pending_row.addWidget(label("Pending · Applied After Server Stops", "muted"))
                    pending_row.addStretch()
                    details.addLayout(pending_row)
                layout.addLayout(details, 1)
                switch = Toggle(desired, "Enable " + name)
                switch.toggled.connect(lambda checked, n=name, k=kind: self.mod_changed(n, checked, k))
                layout.addWidget(switch)
                self.mods_layout.addWidget(row)
                from .advanced import divider
                self.mods_layout.addWidget(divider())
        except (OSError, ValueError) as exc:
            if p: self.append_log(p.id, f"--- Content list error: {exc} ---\n")

    def mod_selection_changed(self, name, checked):
        if checked: self.checked_mods.add(name)
        else: self.checked_mods.discard(name)
        self.update_mod_toolbar()

    def update_mod_toolbar(self):
        bar = self.mod_batch_bar
        self.mod_batch_count.setText(f"{len(self.checked_mods)} selected")
        self.mod_batch_anim.stop()
        if self.checked_mods:
            bar.show()
            self.mod_batch_anim.setStartValue(bar.maximumHeight())
            self.mod_batch_anim.setEndValue(bar.sizeHint().height())
            self.mod_batch_anim.start()
        else:
            bar.hide()
            bar.setMaximumHeight(0)

    def clear_mod_selection(self):
        if not hasattr(self, "mod_batch_bar"): return
        self.checked_mods.clear()
        for i in range(self.mods_layout.count()):
            widget = self.mods_layout.itemAt(i).widget()
            if widget:
                for check in widget.findChildren(QCheckBox):
                    check.blockSignals(True)
                    check.setChecked(False)
                    check.blockSignals(False)
        self.update_mod_toolbar()

    def mod_batch(self, enabled):
        p = self.current()
        if not p or p.id in self.maintenance: return
        kind = "plugin" if is_plugin_server(p) else "mod"
        errors = []
        count = len(self.checked_mods)
        for name in tuple(self.checked_mods):
            try: request_mod(p.folder, name, enabled, p.id not in self.active, kind)
            except (OSError, ValueError) as exc: errors.append(f"{name}: {exc}")
        self.refresh_mods()
        if errors: QMessageBox.warning(self, "Some changes failed", "\n".join(errors))
        else: notify(self, "Content updated", f"{count} items")

    def mod_changed(self, name, enabled, kind):
        p = self.current()
        if not p or p.id in self.maintenance: return
        try:
            request_mod(p.folder, name, enabled, p.id not in self.active, kind)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Content change failed", str(exc))
        else:
            notify(self, "Content updated", name + (" · enabled" if enabled else " · disabled"))
        self.refresh_mods()

    def append_log(self, ident, line, display=True):
        self.logs.setdefault(ident, deque(maxlen=5000)).append(line)
        if display and ident == self.selected:
            self.insert_lines(self.raw, [line], raw=True)
            clean = clean_line(line)
            if clean: self.insert_lines(self.pretty, [clean + "\n"])

    def apply_console_theme(self):
        colors = self.prefs.colors
        for edit in (self.pretty, self.raw):
            mono = QApplication.instance().property("monoFontFamily") or "Consolas"
            edit.setStyleSheet(f"background:{colors['background']}; color:{colors['text']}; font-family:'{mono}'; font-size:10pt; border:0; border-radius:8px;")

    def line_color(self, line, raw=False):
        colors = self.prefs.colors
        if raw and re.search(r"/(?:ERROR|FATAL)\]", line): return colors["error"]
        if raw and "/WARN]" in line: return colors["warning"]
        if "Done (" in line or "joined the game" in line: return colors["success"]
        if line.startswith("---"): return colors["accent"]
        return colors["text"]

    def insert_lines(self, widget, lines, raw=False):
        cursor = widget.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        formats = {}
        cursor.beginEditBlock()
        try:
            for line in lines:
                color = self.line_color(line, raw)
                if color not in formats:
                    fmt = QTextCharFormat()
                    fmt.setForeground(QColor(color))
                    formats[color] = fmt
                cursor.insertText(line, formats[color])
        finally:
            cursor.endEditBlock()
        widget.setTextCursor(cursor)
        widget.ensureCursorVisible()

    def render_console(self):
        self.raw.clear()
        self.pretty.clear()
        lines = self.logs.get(self.selected, [])
        self.insert_lines(self.raw, lines, raw=True)
        self.insert_lines(self.pretty, (clean + "\n" for line in lines if (clean := clean_line(line))))
        if not lines:
            self.pretty.setPlainText("Start a server to see its highlights here.")
            self.raw.setPlainText("Raw process output will appear here.")

    def clear_console(self):
        if self.selected:
            self.logs.pop(self.selected, None)
            self.render_console()

    def poll(self):
        pending = []
        for _ in range(300):
            try: ident, kind, value = self.events.get_nowait()
            except queue.Empty: break
            if kind == "line":
                self.append_log(ident, value, display=False)
                if ident == self.selected: pending.append(value)
                proc = self.active.get(ident)
                if proc and not proc.ready and "Done (" in value:
                    proc.ready = True
                    if p := next((p for p in self.profiles if p.id == ident), None):
                        notify(self, "Server ready", p.name)
                    self.refresh_servers()
                    pending.clear()
            elif kind == "stop_timeout":
                seconds = int(value)
                self.append_log(ident,
                    f"--- Graceful stop timed out after {seconds} seconds; force-stopping the server process tree. ---\n")
                profile = next((p for p in self.profiles if p.id == ident), None)
                if profile:
                    notify(self, "Server stop timed out", f"Force-stopping {profile.name}.", "error")
                self.refresh_servers()
            elif kind == "exit":
                proc = self.active.pop(ident, None)
                outcome = "Force Stopped" if proc and proc.force_requested else "Stopped" if proc and proc.stopping else "Exited"
                self.append_log(ident, f"--- Server {outcome} (exit code {value}) ---\n")
                p = next((p for p in self.profiles if p.id == ident), None)
                if p:
                    notify(self, "Server Stopped" if value == 0 else "Server Exited",
                           p.name + f" · exit code {value}", "success" if value == 0 else "error")
                if p:
                    try: apply_changes(p.folder)
                    except (OSError, ValueError) as exc:
                        self.append_log(ident, f"--- Server stopped, but queued changes could not be applied yet: {exc} ---\n")
                        notify(self, "Changes Still Pending", "A file is still in use. Close it, then start the server again.", "error")
                if p and self.selected == ident:
                    self.refresh_mods()
                self.refresh_servers()
                pending.clear()
        self.insert_lines(self.raw, pending, raw=True)
        self.insert_lines(self.pretty, (clean + "\n" for line in pending if (clean := clean_line(line))))
        if not self.active and self.events.empty(): self.timer.stop()

    def is_chrome_maximized(self):
        return self._pseudo_maximized or self.isMaximized()

    def toggle_maximize(self):
        """Fill the active screen without entering Windows' layered-window maximize path."""
        from .crash_reporting import record_event
        current = self.geometry()
        record_event("MAXIMIZE ACTION BEGIN",
                     f"pseudo={self._pseudo_maximized} native={self.isMaximized()} "
                     f"geometry={current.x()},{current.y()},{current.width()},{current.height()}")
        if self._pseudo_maximized:
            geometry = self._restore_geometry
            self._pseudo_maximized = False
            self._restore_geometry = None
            if geometry is not None:
                self.setGeometry(geometry)
        elif self.isMaximized():
            self.showNormal()
        else:
            screen = self.screen()
            if screen is None:
                screen = QApplication.primaryScreen()
            if screen is None:
                return
            self._restore_geometry = self.geometry()
            self._pseudo_maximized = True
            self.setGeometry(screen.availableGeometry())
        if hasattr(self, "chrome"):
            self.chrome.sync_state()
        geometry = self.geometry()
        record_event("MAXIMIZE ACTION END",
                     f"pseudo={self._pseudo_maximized} native={self.isMaximized()} "
                     f"geometry={geometry.x()},{geometry.y()},{geometry.width()},{geometry.height()}")

    def closeEvent(self, event):
        lifecycle = getattr(self, "lifecycle", None)
        if lifecycle and not lifecycle.exiting:
            event.ignore()
            lifecycle.request_close()
            return
        if self.maintenance:
            QMessageBox.information(self, "Maintenance in progress", "Wait for server maintenance to finish.")
            event.ignore()
        elif self.active:
            QMessageBox.information(self, "Servers running", "Stop all servers before closing BlockConsole.")
            event.ignore()
        elif self.files.busy:
            QMessageBox.information(self, "File operation in progress", "Wait for the file operation to finish.")
            event.ignore()
        elif self.browser.busy:
            QMessageBox.information(self, "Download in progress", "Wait for the catalog operation to finish.")
            event.ignore()
        else:
            self.browser.cancel_queued_images()
            event.accept()


def main(app=None, startup_splash=None):
    from .lifecycle import Instance, Lifecycle, wait_for_restart_parent
    from .crash_reporting import install as install_crash_reporting, record_event
    install_crash_reporting()
    record_event("BOOT", "entering main")
    wait_for_restart_parent()
    app = app or QApplication(sys.argv)
    record_event("BOOT", "QApplication created")
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    instance = Instance(app)
    if not instance.claim():
        if startup_splash is not None:
            startup_splash.close()
        return
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    load_fonts(app)
    app.setStyleSheet(STYLE)
    app._rounded_popups = RoundedPopups(app)
    app.installEventFilter(app._rounded_popups)
    app._smooth_interaction = SmoothInteraction(app)
    app.installEventFilter(app._smooth_interaction)
    window = Window()
    window.lifecycle = Lifecycle(app, window, instance)
    record_event("WINDOW", "window constructed")
    window.show()
    record_event("WINDOW", "window shown")
    if startup_splash is not None:
        startup_splash.dismiss()
    sys.exit(app.exec())


