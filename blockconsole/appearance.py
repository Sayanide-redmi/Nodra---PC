from .theme import set_theme_sheet, theme_color
"""MOTD presets and server icon editor."""
import html
import re
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QPixmap, QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QTextEdit,
                               QFileDialog, QCheckBox, QMessageBox)
from .browser import button
from .widgets import Toggle
from .storage import state_dir, read_json, write_json, read_motd

COLORS = dict(zip("0123456789abcdef", ["#000000", "#0000aa", "#00aa00", "#00aaaa",
    "#aa0000", "#aa00aa", "#ffaa00", "#aaaaaa", "#555555", "#5555ff", "#55ff55",
    "#55ffff", "#ff5555", "#ff55ff", "#ffff55", "#ffffff"]))


def expand_codes(text):
    return re.sub(r"&([0-9a-fk-or])", lambda m: "§" + m.group(1).lower(), text, flags=re.I)


def motd_html(text):
    color, bold, italic, underline = "#aaaaaa", False, False, False
    result = []
    text = expand_codes(text)
    i = 0
    while i < len(text):
        if text[i] == "§" and i + 1 < len(text):
            code = text[i+1].lower()
            if code in COLORS:
                color, bold, italic, underline = COLORS[code], False, False, False
            elif code == "r": color, bold, italic, underline = "#aaaaaa", False, False, False
            elif code == "l": bold = True
            elif code == "o": italic = True
            elif code == "n": underline = True
            i += 2
            continue
        style = f"color:{color};font-weight:{'bold' if bold else 'normal'};font-style:{'italic' if italic else 'normal'};text-decoration:{'underline' if underline else 'none'}"
        result.append("<br>" if text[i] == "\n" else f'<span style="{style}">{html.escape(text[i])}</span>')
        i += 1
    return "".join(result)


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class Appearance(QWidget):
    def __init__(self, profile, can_save=lambda: True):
        super().__init__()
        self.profile = profile
        self.can_save = can_save
        self.folder = None
        self.presets = []
        self.index = 0
        self.icon = QImage()
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Server appearance", objectName="cardTitle"))
        layout.addWidget(QLabel("Presets and icon are applied on the next server start.", objectName="muted"))
        row = QHBoxLayout()
        self.preset = QComboBox()
        row.addWidget(self.preset, 1)
        row.addWidget(button("Add preset", self.add))
        row.addWidget(button("Remove", self.remove))
        layout.addLayout(row)
        self.editor = QTextEdit()
        self.editor.setPlaceholderText("Enter an MOTD. Use §a or &a for green, and Enter for a second line.")
        self.editor.setMaximumHeight(120)
        layout.addWidget(self.editor)
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        set_theme_sheet(self.preview, "background:#151321; border:1px solid #514667; border-radius:12px; padding:14px;")
        layout.addWidget(self.preview)
        self.rotate = Toggle(False, "Cycle presets on each server start")
        rotate_row = QHBoxLayout()
        rotate_row.addWidget(QLabel("Cycle presets on each server start"), 1)
        rotate_row.addWidget(self.rotate)
        layout.addLayout(rotate_row)
        iconrow = QHBoxLayout()
        self.icon_view = QLabel("No icon")
        self.icon_view.setFixedSize(72, 72)
        self.icon_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        iconrow.addWidget(self.icon_view)
        iconrow.addWidget(button("Choose icon", self.choose_icon))
        iconrow.addStretch()
        layout.addLayout(iconrow)
        layout.addWidget(button("Save appearance", self.save, True), alignment=Qt.AlignmentFlag.AlignRight)
        self.preset.currentIndexChanged.connect(self.switch)
        self.editor.textChanged.connect(self.update_preview)

    def load(self, profile):
        self.folder = profile.folder if profile else None
        self.setEnabled(bool(profile))
        if not profile: return
        state = state_dir(self.folder)
        config = read_json(state / "appearance.json", {})
        self.presets = list(config.get("motds") or [read_motd(self.folder)])
        self.index = min(max(int(config.get("index", 0)), 0), len(self.presets)-1)
        self.rotate.setChecked(bool(config.get("rotate", False)))
        self.icon = QImage(str(state / "server-icon.png"))
        if self.icon.isNull():
            self.icon = QImage(str(Path(self.folder) / "server-icon.png"))
        self.show_icon()
        self.refresh()

    def refresh(self):
        self.preset.blockSignals(True)
        self.preset.clear()
        for i in range(len(self.presets)): self.preset.addItem(f"Preset {i+1}")
        self.preset.setCurrentIndex(self.index)
        self.preset.blockSignals(False)
        self.editor.setPlainText(self.presets[self.index])

    def switch(self, index):
        if not 0 <= index < len(self.presets): return
        self.presets[self.index] = self.editor.toPlainText()
        self.index = index
        self.editor.setPlainText(self.presets[index])

    def update_preview(self):
        self.preview.setText("<b>Server list preview</b><br>" + motd_html(self.editor.toPlainText()))

    def add(self):
        if not self.folder: return
        self.presets[self.index] = self.editor.toPlainText()
        self.presets.append("A Minecraft Server")
        self.index = len(self.presets)-1
        self.refresh()

    def remove(self):
        if len(self.presets) <= 1: return
        self.presets.pop(self.index)
        self.index = min(self.index, len(self.presets)-1)
        self.refresh()

    def choose_icon(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose server icon", "", "Images (*.png *.jpg *.jpeg *.webp)")
        if not path: return
        source = QImage(path)
        if source.isNull():
            QMessageBox.warning(self, "Invalid image", "Could not read this image.")
            return
        scaled = source.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        canvas = QImage(64, 64, QImage.Format.Format_ARGB32)
        canvas.fill(QColor("transparent"))
        painter = QPainter(canvas)
        painter.drawImage((64-scaled.width())//2, (64-scaled.height())//2, scaled)
        painter.end()
        self.icon = canvas
        self.show_icon()

    def show_icon(self):
        if self.icon.isNull():
            self.icon_view.setText("No icon")
        else:
            self.icon_view.setPixmap(QPixmap.fromImage(self.icon))

    def save(self):
        if not self.folder: return
        if not self.can_save():
            QMessageBox.information(self, "Server busy", "Wait for server maintenance to finish.")
            return
        self.presets[self.index] = self.editor.toPlainText()
        state = state_dir(self.folder)
        old = read_json(state / "appearance.json", {})
        config = {"motds": [expand_codes(p) for p in self.presets], "rotate": self.rotate.isChecked(),
                  "index": self.index}
        try:
            state.mkdir(parents=True, exist_ok=True)
            if not self.icon.isNull() and not self.icon.save(str(state / "server-icon.png"), "PNG"):
                raise OSError("Could not save server icon.")
            write_json(state / "appearance.json", config)
        except OSError as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return
        from .notifications import notify
        notify(self.window(), "Appearance saved", "Changes apply on the next server start.")

