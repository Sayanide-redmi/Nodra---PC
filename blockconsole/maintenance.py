"""Recoverable server maintenance. Server folders are moved, never erased."""
from dataclasses import asdict, replace
from pathlib import Path
from uuid import uuid4
import os
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QCheckBox,
    QPushButton, QLineEdit)
from .profiles import Profile
from .provision import ServerSpec, provision, releases
from .browser import Job
from .storage import write_json, read_json
from .inline_dialogs import exec_inline


def server_folder(profile, other_profiles=()):
    raw = Path(profile.folder).absolute()
    if raw.is_symlink() or (hasattr(raw, "is_junction") and raw.is_junction()):
        raise ValueError("Linked server folders cannot be moved.")
    root = raw.resolve()
    app = Path(__file__).resolve().parent.parent
    home = Path.home().resolve()
    if not root.is_dir() or root == Path(root.anchor) or root == home or app.is_relative_to(root):
        raise ValueError("This folder cannot be moved as a server.")
    for other in other_profiles:
        if other.id == profile.id: continue
        other_root = Path(other.folder).resolve()
        if other_root.is_relative_to(root) or root.is_relative_to(other_root):
            raise ValueError("Server folders overlap. Separate them before moving this server.")
    return root


def trash_server(profile, others=()):
    root = server_folder(profile, others)
    entry = root.parent / ".blockconsole-server-trash" / uuid4().hex
    entry.mkdir(parents=True)
    write_json(entry / "profile.json", asdict(profile))
    try: root.rename(entry / "server")
    except OSError as exc:
        raise OSError(f"Could not move the server to trash: {exc}") from exc
    return entry


def restore_server(entry):
    entry = Path(entry)
    profile = Profile(**read_json(entry / "profile.json", {}))
    target = Path(profile.folder)
    if target.exists(): raise FileExistsError("The original server location is occupied.")
    (entry / "server").rename(target)
    return profile


def reset_server_folder(profile, spec, others=(), progress=lambda _: None):
    root = server_folder(profile, others)
    fresh = provision(spec, progress)
    staged = Path(fresh.folder)
    try:
        entry = trash_server(profile, others)
    except Exception:
        raise RuntimeError(f"Could not move the old server. Fresh installation remains at {staged}.")
    try:
        staged.rename(root)
    except OSError:
        restore_server(entry)
        raise RuntimeError(f"Could not activate the new server. Old server restored; fresh installation remains at {staged}.")
    fresh = replace(fresh, id=profile.id, name=profile.name, folder=str(root),
                    description=profile.description, join_address=profile.join_address)
    return fresh, entry


class ResetDialog(QDialog):
    releases_ready = Signal(object)

    def __init__(self, profile, parent):
        super().__init__(parent)
        self.profile = profile
        self.spec = None
        self.setWindowTitle("Reset server")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Reset server", objectName="title"))
        warning = QLabel("A fresh installation replaces this server. The old folder is moved to server trash.")
        warning.setWordWrap(True)
        layout.addWidget(warning)
        self.loader = QComboBox()
        self.loader.addItems(["Vanilla", "Fabric", "Paper", "Quilt", "Forge", "NeoForge", "Velocity"])
        self.loader.setCurrentText(profile.loader or "Vanilla")
        self.game = QComboBox()
        self.game.setEditable(True)
        self.game.setPlaceholderText("Minecraft version")
        for label, field in (("Software", self.loader), ("Minecraft version", self.game)):
            layout.addWidget(QLabel(label, objectName="section")); layout.addWidget(field)
        self.contact = QLineEdit()
        self.contact.setPlaceholderText("Email or project URL")
        self.contact_label = QLabel("Paper download contact", objectName="section")
        layout.addWidget(self.contact_label)
        layout.addWidget(self.contact)
        self.loader.currentTextChanged.connect(self.update_contact)
        self.update_contact(self.loader.currentText())
        self.eula = InsetCheckBox("I accept the Minecraft EULA for the new installation")
        self.confirm = InsetCheckBox("I understand the current server will be replaced")
        layout.addWidget(self.eula); layout.addWidget(self.confirm)
        row = QHBoxLayout(); row.addStretch()
        cancel = QPushButton("Cancel"); cancel.clicked.connect(self.reject); row.addWidget(cancel)
        self.go = QPushButton("Reset server"); self.go.setObjectName("primary")
        self.go.clicked.connect(self.prepare); row.addWidget(self.go); layout.addLayout(row)
        self.releases_ready.connect(self.loaded, Qt.ConnectionType.QueuedConnection)
        self.job = Job(releases)
        self.job.signals.done.connect(self.releases_ready.emit)
        self.job.signals.failed.connect(lambda error: self.releases_ready.emit(error))
        from PySide6.QtCore import QThreadPool
        QThreadPool.globalInstance().start(self.job)

    def loaded(self, versions):
        if isinstance(versions, list): self.game.addItems(versions)
        else: self.game.setToolTip(str(versions))

    def update_contact(self, loader):
        self.contact.setVisible(loader == "Paper")
        self.contact_label.setVisible(loader == "Paper")

    def prepare(self):
        if not self.eula.isChecked() or not self.confirm.isChecked() or not self.game.currentText().strip(): return
        if self.loader.currentText() == "Paper" and not self.contact.text().strip():
            self.contact.setFocus()
            return
        from uuid import uuid4
        self.spec = ServerSpec(str(Path(self.profile.folder).parent), ".blockconsole-reset-"+uuid4().hex,
            self.profile.description, "A Minecraft Server", self.game.currentText().strip(), self.loader.currentText(),
            "java", self.profile.min_gb, self.profile.max_gb, eula=True, auto_java=True,
            paper_contact=self.contact.text().strip())
        self.accept()
