"""Server selection and the selected server's live overview."""
import shutil
import time
from datetime import datetime
from itertools import islice
from pathlib import Path
import psutil
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame,
    QPushButton, QScrollArea)
from .widgets import icon, ThemedIconLabel
from .browser import button
from .server_controls import ServerControl, StateBadge, LoaderBadge, profile_loader


def text(value, name=""):
    w = QLabel(value)
    w.setObjectName(name)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    return w


def installation_status(profile):
    """Check the selected local installation without starting it."""
    if not profile: return ("No server selected", "No server selected")
    root = Path(profile.folder)
    if not root.is_dir(): return ("Folder missing", "Unavailable")
    files = [arg[1:] for arg in (profile.launch_args or ()) if arg.startswith("@")]
    if not profile.launch_args:
        files = [profile.jar] if profile.jar else []
    if not files: return ("Available", "No launcher configured")
    try:
        missing = [name for name in files if not (root / name).is_file()]
    except OSError:
        return ("Available", "Unable to check launcher")
    return ("Available", "Missing: " + ", ".join(missing) if missing else "Available")


class Metrics:
    def __init__(self):
        self.previous = {}
        self.disk_cache = {}

    def sample(self, process):
        if not process or not process.running or not process.process: return None
        pid = process.process.pid
        try:
            parent = psutil.Process(pid)
            members = [parent, *parent.children(recursive=True)]
            now = time.monotonic()
            previous = self.previous.get(pid, {})
            current = {}
            cpu_delta = memory = 0
            measured = False
            for member in members:
                try:
                    key = (member.pid, member.create_time())
                    cpu = member.cpu_times()
                    total = cpu.user + cpu.system
                    current[key] = (now, total)
                    if key in previous:
                        then, old = previous[key]
                        if now > then:
                            cpu_delta += max(0, total-old) / (now-then) * 100
                            measured = True
                    memory += member.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            self.previous = {pid: current}
            return (cpu_delta if measured else None, memory,
                    max(0, now - (process.started_at or now)))
        except (psutil.Error, OSError):
            self.previous.pop(pid, None)
            return None

    def disk(self, folder):
        now = time.monotonic()
        cached = self.disk_cache.get(folder)
        if cached and now - cached[0] < 15: return cached[1]
        try: value = shutil.disk_usage(folder)
        except OSError: value = None
        self.disk_cache[folder] = (now, value)
        return value


class StatCard(QFrame):
    clicked = Signal()

    def __init__(self, title, symbol):
        super().__init__()
        self.setObjectName("dashboardCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor if title == "Server address" else Qt.CursorShape.ArrowCursor)
        if title == "Server address":
            self.setToolTip("Click to copy the server address")
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 12, 14, 12)
        row = QHBoxLayout()
        glyph = ThemedIconLabel(symbol, size=18)
        glyph.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(glyph)
        heading = text(title.upper(), "muted")
        heading.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(heading)
        row.addStretch()
        col.addLayout(row)
        self.value = text("—", "cardTitle")
        self.caption = text("", "muted")
        for child in (self.value, self.caption):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            col.addWidget(child)

    def mouseReleaseEvent(self, event):
        if self.objectName() == "dashboardCard" and self.toolTip() and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def set(self, value, caption):
        if self.value.text() != value: self.value.setText(value)
        if self.caption.text() != caption: self.caption.setText(caption)


class Dashboard(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window, self.metrics, self.signature = window, Metrics(), None
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(2000)
        self.refresh_timer.timeout.connect(self.tick)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(8, 12, 8, 8)
        self.layout.setSpacing(12)
        self.layout.addWidget(text("Dashboard", "title"))
        self.layout.addWidget(text("Overview of the selected server", "muted"))
        self.updated = text("Live metrics refresh every 2 seconds while visible", "muted")
        self.layout.addWidget(self.updated)
        status = QFrame()
        status.setObjectName("dashboardCard")
        col = QVBoxLayout(status)
        col.setContentsMargins(16, 14, 16, 14)
        row = QHBoxLayout()
        labels = QVBoxLayout()
        self.status = text("No server selected", "cardTitle")
        self.state_badge = StateBadge()
        self.loader_badge = LoaderBadge("Custom")
        status_line = QHBoxLayout()
        status_line.addWidget(self.status)
        status_line.addWidget(self.state_badge)
        status_line.addWidget(self.loader_badge)
        status_line.addStretch()
        labels.addLayout(status_line)
        self.summary = text("Choose a server from Servers.", "muted")
        labels.addWidget(self.summary)
        row.addLayout(labels, 1)
        self.control = ServerControl(window)
        self.manage = button("Manage", lambda: window.manage_server(window.selected))
        self.choose = button("Servers", window.open_servers)
        for b in (self.control, self.manage, self.choose): row.addWidget(b)
        col.addLayout(row)
        self.layout.addWidget(status)
        grid = QGridLayout()
        self.cards = {}
        for i, (title, symbol) in enumerate((("CPU", "sliders"), ("Memory", "server"),
                ("Disk", "folder"), ("Uptime", "refresh"), ("Server address", "copy"), ("Platform", "box"))):
            card = StatCard(title, symbol)
            self.cards[title] = card
            if title == "Server address":
                card.clicked.connect(window.copy_address)
            if i < 4: grid.addWidget(card, 0, i)
            else: grid.addWidget(card, 1, (i-4)*2, 1, 2)
        self.layout.addLayout(grid)
        from .appearance import Appearance
        appearance_card = QFrame()
        appearance_card.setObjectName("dashboardCard")
        appearance_layout = QVBoxLayout(appearance_card)
        appearance_layout.setContentsMargins(16, 14, 16, 14)
        self.appearance = Appearance(window.current,
            lambda: bool(window.current()) and window.current().id not in window.maintenance)
        appearance_layout.addWidget(self.appearance)
        self.layout.addWidget(appearance_card)
        from .network_panel import NetworkPanel
        self.network = NetworkPanel(window)
        self.layout.addWidget(self.network)
        checks = QFrame()
        checks.setObjectName("dashboardCard")
        check_layout = QVBoxLayout(checks)
        heading = QHBoxLayout()
        heading.addWidget(ThemedIconLabel("refresh", size=18))
        heading.addWidget(text("Installation Checks", "cardTitle"))
        heading.addStretch()
        check_layout.addLayout(heading)
        self.folder_check = text("", "muted")
        self.launcher_check = text("", "muted")
        self.process_check = text("", "muted")
        for item in (self.folder_check, self.launcher_check, self.process_check):
            check_layout.addWidget(item)
        self.layout.addWidget(checks)
        self.activity = text("No recent activity", "muted")
        self.layout.addWidget(text("Recent activity", "section"))
        self.layout.addWidget(self.activity)
        from .server_settings import ServerSettings
        self.settings = ServerSettings(window)
        self.layout.addWidget(self.settings)
        self.layout.addStretch()

    def showEvent(self, event):
        super().showEvent(event)
        self.tick()
        self.refresh_timer.start()

    def hideEvent(self, event):
        self.refresh_timer.stop()
        super().hideEvent(event)

    def rebuild(self):
        p = self.window.current()
        self.network.load_profile(p)
        self.settings.setVisible(not p or p.loader != "Velocity")
        signature = (p.id, p.name, p.loader, self.window.status(p.id)) if p else None
        if signature != self.signature:
            if p:
                state = self.window.status(p.id)
                self.status.setText(p.name)
                self.state_badge.set_state(state)
                self.loader_badge.set_loader(profile_loader(p))
                self.summary.setText(p.description or p.folder)
            else:
                self.status.setText("No server selected")
                self.summary.setText("Choose a server from Servers.")
            self.signature = signature
        self.control.sync()
        self.manage.setEnabled(bool(p))
        self.tick()

    def tick(self):
        from .ui import clean_line
        self.control.sync()
        p = self.window.current()
        proc = self.window.active.get(p.id) if p else None
        folder, launcher = installation_status(p)
        self.folder_check.setText("Server folder  ·  " + folder)
        self.launcher_check.setText("Launcher files  ·  " + launcher)
        state = "No server selected" if not p else self.window.status(p.id)
        self.process_check.setText("Nodra process  ·  " + state)
        self.status.setText(p.name if p else "No server selected")
        self.state_badge.set_state(state)
        self.loader_badge.set_loader(profile_loader(p))
        sample = self.metrics.sample(proc)
        if sample:
            cpu, memory, uptime = sample
            seconds = int(uptime)
            self.cards["CPU"].set("—" if cpu is None else f"{cpu:.1f}%", "Process tree CPU")
            self.cards["Memory"].set(f"{memory/1048576:.0f} MB", "Process tree memory")
            self.cards["Uptime"].set(f"{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}", "Process uptime")
        elif proc and proc.running:
            self.cards["CPU"].set("—", "Metrics unavailable")
            self.cards["Memory"].set("—", "Metrics unavailable")
            now = time.monotonic()
            seconds = int(max(0, now - (proc.started_at or now)))
            self.cards["Uptime"].set(f"{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}", "Process uptime")
        else:
            for key in ("CPU", "Memory", "Uptime"): self.cards[key].set("—", "Offline")
            self.metrics.previous.clear()
        disk = self.metrics.disk(p.folder) if p else None
        self.cards["Disk"].set(f"{disk.free/1073741824:.1f} GB" if disk else "—", "Free on drive")
        self.cards["Server address"].set(self.window.address.currentText() if p else "—", "Join address")
        platform = profile_loader(p) if p else None
        self.cards["Platform"].set(platform or "—", "Server software")
        lines = self.window.logs.get(p.id, ()) if p else ()
        messages = []
        for line in islice(reversed(lines), 100):
            clean = clean_line(line)
            if clean:
                messages.append(clean)
                if len(messages) == 5: break
        self.activity.setText("\n".join(messages) or "No recent activity")
        self.updated.setText("Last refreshed " + datetime.now().strftime("%H:%M:%S") + "  ·  every 2s")
