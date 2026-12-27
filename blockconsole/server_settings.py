"""Selected server profile and common gameplay settings."""
from dataclasses import replace
import re
from pathlib import Path
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QSpinBox, QComboBox)
from .advanced import setting_row, divider
from .browser import button
from .inline_dialogs import MessageBox
from .notifications import notify
from .widgets import Toggle, ThemedSpinBox
from .provision import DEFAULTS, CHOICES, RANGES
from .storage import decode_property, encode_property
from . import files


class ServerSettings(QWidget):
    KEYS = ("max-players", "gamemode", "difficulty", "pvp", "allow-flight",
            "level-seed", "hardcore")

    def __init__(self, window):
        super().__init__()
        self.window, self.profile_id, self.original = window, None, None
        layout = QVBoxLayout(self)
        layout.addWidget(divider())
        config = QFrame()
        config.setObjectName("dashboardCard")
        config_layout = QVBoxLayout(config)
        layout.addWidget(config)
        header = QHBoxLayout()
        header.addWidget(QLabel("Server configuration", objectName="cardTitle"))
        header.addStretch()
        header.addWidget(button("Save changes", self.save_properties, True))
        config_layout.addLayout(header)
        grid = QGridLayout()
        self.fields = {}
        for i, key in enumerate(self.KEYS):
            cell = QWidget()
            col = QVBoxLayout(cell); col.setContentsMargins(0, 4, 8, 4)
            col.addWidget(QLabel(key.replace("-", " ").title(), objectName="muted"))
            default = DEFAULTS.get(key, False)
            if key in CHOICES:
                field = QComboBox(); field.addItems(CHOICES[key])
            elif isinstance(default, bool):
                field = Toggle(default, key)
            elif isinstance(default, int):
                field = ThemedSpinBox(); field.setRange(*RANGES.get(key, (0, 2147483647)))
            else: field = QLineEdit()
            self.fields[key] = field
            col.addWidget(field)
            grid.addWidget(cell, i//2, i%2)
        config_layout.addLayout(grid)
        config_layout.addWidget(QLabel("Stop the server before saving changes.", objectName="muted"))
        layout.addWidget(divider())
        layout.addWidget(QLabel("Server profile", objectName="cardTitle"))
        self.name, self.java, self.address = QLineEdit(), QLineEdit(), QLineEdit()
        self.minimum, self.maximum = ThemedSpinBox(), ThemedSpinBox()
        for field in (self.minimum, self.maximum):
            field.setRange(1, 256); field.setSuffix(" GB")
        ram = QWidget(); row = QHBoxLayout(ram); row.setContentsMargins(0,0,0,0)
        row.addWidget(self.minimum); row.addWidget(self.maximum)
        for title, desc, control in (
            ("Display name", "Name shown in Nodra.", self.name),
            ("Join hostname", "Optional existing hostname and port.", self.address),
            ("Java executable", "Java used on the next start.", self.java),
            ("Memory range", "Minimum and maximum Java heap.", ram)):
            layout.addWidget(setting_row(title, desc, control))
        actions = QHBoxLayout()
        actions.addWidget(button("More profile options", window.edit_profile))
        actions.addWidget(button("Save profile", self.save_profile, True))
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(divider())
        danger = QFrame()
        danger.setObjectName("dashboardCard")
        danger_layout = QVBoxLayout(danger)
        danger_layout.addWidget(QLabel("Danger zone", objectName="cardTitle"))
        danger_layout.addWidget(QLabel("Server maintenance and removal.", objectName="muted"))
        for title, description, action in (
            ("Reset server", "Install fresh software. The previous folder is moved to server trash.", window.reset_server),
            ("Delete server", "Remove this profile and move its folder to server trash.", window.delete_server),
        ):
            danger_layout.addWidget(divider())
            row = QHBoxLayout()
            copy = QVBoxLayout()
            copy.addWidget(QLabel(title, objectName="section"))
            detail = QLabel(description, objectName="muted")
            detail.setWordWrap(True)
            copy.addWidget(detail)
            row.addLayout(copy, 1)
            row.addWidget(button(title, action))
            danger_layout.addLayout(row)
        layout.addWidget(danger)

    def load_profile(self, profile):
        ident = (profile.id, profile.name, profile.java, profile.min_gb, profile.max_gb, profile.join_address) if profile else None
        if ident == self.profile_id: return
        self.profile_id = ident
        self.name.setText(profile.name if profile else "")
        self.java.setText(profile.java if profile else "")
        self.address.setText(profile.join_address if profile else "")
        self.minimum.setValue(profile.min_gb if profile else 2)
        self.maximum.setValue(profile.max_gb if profile else 4)
        props = {}
        self.original = None
        if profile:
            path = Path(profile.folder)/"server.properties"
            if path.is_file():
                try: self.original = path.read_bytes()
                except OSError: self.original = None
            if self.original is not None:
                for line in self.original.decode("latin-1").splitlines():
                    key, sep, val = line.partition("=")
                    if sep and not key.startswith(("#", "!")): props[key.strip()] = decode_property(val)
        for key, field in self.fields.items():
            default = DEFAULTS.get(key, False)
            val = props.get(key, default)
            if isinstance(field, Toggle): field.setChecked(str(val).lower() == "true")
            elif isinstance(field, QComboBox): field.setCurrentText(str(val))
            elif isinstance(field, QSpinBox):
                try: field.setValue(int(val))
                except ValueError: field.setValue(int(default))
            else: field.setText(str(val))

    def save_properties(self):
        p = self.window.current()
        if not p: return
        if p.id in self.window.active or p.id in self.window.maintenance:
            MessageBox.information(self, "Server running", "Stop the server before saving configuration.")
            return
        root = Path(p.folder); path = root/"server.properties"
        try:
            current = path.read_bytes() if path.exists() else None
            if current != self.original: raise ValueError("Configuration changed on disk. Reload the server before saving.")
            values = {}
            for key, field in self.fields.items():
                if isinstance(field, Toggle): value = str(field.isChecked()).lower()
                elif isinstance(field, QComboBox): value = field.currentText()
                elif isinstance(field, QSpinBox): value = str(field.value())
                else: value = field.text()
                values[key] = encode_property(value)
            lines = (current or b"").decode("latin-1").splitlines()
            for i, line in enumerate(lines):
                key, sep, _ = line.partition("=")
                if sep and key.strip() in values:
                    lines[i] = key + "=" + values.pop(key.strip())
            lines.extend(k+"="+v for k,v in values.items())
            content = ("\n".join(lines)+"\n").encode("latin-1")
            if current is not None:
                files.save_text(root, path, content.decode("latin-1"), "latin-1", "\n", current)
            else: files.atomic_bytes(path, content)
            self.original = content
            notify(self.window, "Server configuration saved", p.name)
        except (OSError, ValueError, RuntimeError, UnicodeError) as exc:
            MessageBox.warning(self, "Save failed", str(exc))

    def save_profile(self):
        p = self.window.current()
        if not p: return
        if p.id in self.window.active or p.id in self.window.maintenance:
            MessageBox.information(self, "Server running", "Stop the server before changing its profile.")
            return
        updated = replace(p, name=self.name.text().strip(), java=self.java.text().strip(),
            min_gb=self.minimum.value(), max_gb=self.maximum.value(), join_address=self.address.text().strip())
        if updated.join_address and not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]{1,5})?", updated.join_address):
            MessageBox.warning(self, "Invalid address", "Enter a hostname with an optional port.")
            return
        if ":" in updated.join_address and not 1 <= int(updated.join_address.rsplit(":", 1)[1]) <= 65535:
            MessageBox.warning(self, "Invalid address", "Port must be between 1 and 65535.")
            return
        try: updated.validate()
        except (OSError, ValueError) as exc:
            MessageBox.warning(self, "Invalid profile", str(exc)); return
        if self.window.save_profiles([updated if x.id == p.id else x for x in self.window.profiles]):
            self.window.refresh_servers()
            notify(self.window, "Profile saved", updated.name)
