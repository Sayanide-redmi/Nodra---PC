"""Compact metadata badges."""
from datetime import datetime, timezone
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QGridLayout, QLabel
from PySide6.QtGui import QFontMetrics

LOADER_COLORS = {"fabric":"#e0bd91", "forge":"#a5baf0", "neoforge":"#ecad83",
                 "quilt":"#c8a7ef", "paper":"#a6c9e8", "spigot":"#dfad8c", "bukkit":"#a8d3b0"}


def badge(name, loader=False):
    color = LOADER_COLORS.get(name.lower(), "#bcb3d0") if loader else "#bcb3d0"
    label = QLabel(name.title() if loader else name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setStyleSheet(f"color:{color}; background:rgba(180,165,215,22); border:1px solid rgba(180,165,215,65); border-radius:8px; padding:2px 7px; font-size:9pt;")
    label.setFixedSize(label.sizeHint())
    return label


def badges(values, width=220):
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(4)
    grid.setVerticalSpacing(4)
    row = col = used = 0
    for name, loader in values:
        item = badge(name, loader)
        size = item.width() + 4
        if col and used + size > width:
            row, col, used = row+1, 0, 0
        grid.addWidget(item, row, col, Qt.AlignmentFlag.AlignLeft)
        col, used = col+1, used+size
    grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    return box


def age(value):
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        days = max(0, (datetime.now(timezone.utc) - date).days)
        if days == 0: return "Today"
        if days < 30: return f"{days}d ago"
        if days < 365: return f"{days//30}mo ago"
        return f"{days//365}y ago"
    except (ValueError, TypeError, AttributeError): return ""

