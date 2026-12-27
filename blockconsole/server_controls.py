"""State-aware controls shared by the dashboard and server picker."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton
from .widgets import icon, ThemedIconLabel


class ServerControl(QPushButton):
    def __init__(self, window, ident=None, compact=False):
        super().__init__()
        self.owner, self.ident = window, ident
        self.compact = compact
        self.mode = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(34 if compact else 64, 32 if compact else 46)
        self.setIconSize(QSize(17, 17) if compact else QSize(23, 23))
        self.clicked.connect(self.perform)

    def sync(self):
        profile = self.owner.profile_for(self.ident)
        proc = self.owner.active.get(profile.id) if profile else None
        mode = "force" if proc and proc.stopping else "stop" if proc else "play"
        self.setEnabled(bool(profile and profile.id not in self.owner.maintenance))
        if mode != self.mode:
            self.mode = mode
            label, bg, hover = {
                "play": ("Start server", "#18834e", "#21a965"),
                "stop": ("Stop server", "#ad3f50", "#ce5063"),
                "force": ("Force stop server", "#ad6423", "#d27c2a"),
            }[mode]
            self.setAccessibleName(label)
            self.setToolTip(label)
            self.setIcon(icon(mode, "#ffffff"))
            self.setStyleSheet(
                f"QPushButton {{ background:{bg}; border:1px solid {bg}; border-radius:9px; padding:0; }}"
                f"QPushButton:hover {{ background:{hover}; }}"
                "QPushButton:disabled { background:#393445; border-color:#393445; }")

    def perform(self):
        if self.mode == "play": self.owner.start_server(self.ident)
        else: self.owner.stop_server(self.ident)


def profile_loader(profile):
    """Resolve a readable loader label from saved metadata or the launch filename."""
    if not profile:
        return "Custom"
    if profile.loader:
        return profile.loader
    name = (profile.jar or "").lower()
    for marker, label in (("paper", "Paper"), ("fabric", "Fabric"), ("quilt", "Quilt"),
                          ("neoforge", "NeoForge"), ("forge", "Forge"), ("velocity", "Velocity")):
        if marker in name:
            return label
    return "Vanilla" if any(word in name for word in ("vanilla", "server.jar")) else "Custom"


class StateBadge(QFrame):
    """Small, consistent status pill for a local server."""
    COLORS = {
        "running": ("#39d99a", "#133b2f", "stop"),
        "starting": ("#f4c76b", "#3a3020", "refresh"),
        "stopping": ("#ffae55", "#3d2b1c", "refresh"),
        "stopped": ("#f08088", "#3b252d", "play"),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("stateBadge")
        row = QHBoxLayout(self)
        row.setContentsMargins(7, 2, 8, 2)
        row.setSpacing(4)
        self.glyph = ThemedIconLabel("play", "#f08088", 13)
        row.addWidget(self.glyph)
        self.label = QLabel()
        row.addWidget(self.label)
        self.set_state("Stopped")

    def set_state(self, state):
        color, background, symbol = self.COLORS.get(state.lower(), ("#aaa1bc", "#302b3b", "server"))
        self.label.setText(state)
        self.label.setStyleSheet(f"color:{color}; font-size:9pt; font-weight:600;")
        self.glyph.source = (symbol, color, 13)
        self.glyph.refresh()
        self.setStyleSheet(
            f"QFrame#stateBadge {{ color:{color}; background:{background}; border:1px solid {color}; "
            f"border-radius:10px; }}")


class LoaderBadge(QFrame):
    """Compact loader tag with a restrained loader-specific icon and color."""
    COLORS = {"fabric": "#70d49a", "quilt": "#bd9af5", "forge": "#efa96a",
              "neoforge": "#ed8f72", "paper": "#75d5a8", "velocity": "#74a8f5",
              "vanilla": "#b5afc3"}

    def __init__(self, loader="Custom", parent=None):
        super().__init__(parent)
        self.setObjectName("loaderBadge")
        row = QHBoxLayout(self)
        row.setContentsMargins(7, 2, 8, 2)
        row.setSpacing(4)
        self.glyph = ThemedIconLabel("box", "#b8a6db", 13)
        row.addWidget(self.glyph)
        self.label = QLabel()
        row.addWidget(self.label)
        self.set_loader(loader)

    def set_loader(self, loader):
        loader = (loader or "Custom").strip()
        color = self.COLORS.get(loader.lower(), "#b8a6db")
        self.label.setText(loader)
        self.label.setStyleSheet(f"color:{color}; font-size:9pt; font-weight:600;")
        self.glyph.source = ("box", color, 13)
        self.glyph.refresh()
        self.setStyleSheet(
            f"QFrame#loaderBadge {{ background:rgba(185,154,250,22); border:1px solid {color}; "
            f"border-radius:9px; }}")
