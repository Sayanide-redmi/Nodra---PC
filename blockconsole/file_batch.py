"""Batch file operations and an in-app destination picker."""
from pathlib import Path
import os
import tempfile
import zipfile
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTreeWidget, QTreeWidgetItem, QPushButton
from . import files
from .inline_dialogs import exec_inline


def checked_paths(root, paths):
    result = list(dict.fromkeys(files.managed(root, p) for p in paths))
    if not result: raise ValueError("Select at least one item.")
    for p in result:
        if not p.exists(): raise FileNotFoundError(str(p))
        if any(p != other and p.is_relative_to(other) for other in result):
            raise ValueError("Select a folder or its contents, not both.")
    return result


def move_many(root, paths, destination):
    paths = checked_paths(root, paths)
    destination = files.inside(root, destination)
    if not destination.is_dir(): raise ValueError("Choose a destination folder.")
    targets = [files.managed(root, destination / p.name) for p in paths]
    if len(set(targets)) != len(targets) or any(t.exists() for t in targets):
        raise FileExistsError("A destination already contains an item with that name.")
    if any(destination.is_relative_to(p) for p in paths):
        raise ValueError("A folder cannot be moved inside itself.")
    moved = []
    try:
        for p, target in zip(paths, targets):
            p.rename(target)
            moved.append((p, target))
    except OSError:
        for p, target in reversed(moved): target.rename(p)
        raise


def trash_many(root, paths):
    entries = []
    try:
        for path in checked_paths(root, paths):
            entries.append(files.trash(root, path))
    except (OSError, ValueError):
        for ident in reversed(entries): files.restore(root, ident)
        raise


def archive_many(root, paths, target):
    paths = checked_paths(root, paths)
    target = files.managed(root, target)
    if target.exists(): raise FileExistsError("Archive already exists.")
    if any(target.is_relative_to(p) for p in paths):
        raise ValueError("Place the archive outside the selected folders.")
    if len({p.name for p in paths}) != len(paths):
        raise ValueError("Selected items must have distinct names.")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f: temp = Path(f.name)
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            for source in paths:
                if source.is_file():
                    archive.write(source, source.name)
                    continue
                archive.write(source, source.name + "/")
                for directory, dirs, names in os.walk(source, followlinks=False):
                    directory = Path(directory)
                    dirs[:] = [d for d in dirs if not (directory/d).is_symlink()
                        and not (hasattr(directory/d, "is_junction") and (directory/d).is_junction())]
                    for name in names:
                        path = files.inside(root, directory/name)
                        archive.write(path, str(path.relative_to(source.parent)))
        os.replace(temp, target)
    finally: temp.unlink(missing_ok=True)


class FolderPicker(QDialog):
    def __init__(self, root, parent):
        super().__init__(parent)
        self.root = Path(root).resolve()
        self.setWindowTitle("Move to folder")
        self.resize(450, 430)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Choose a destination", objectName="title"))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        layout.addWidget(self.tree)
        item = QTreeWidgetItem([self.root.name])
        item.setData(0, Qt.ItemDataRole.UserRole, str(self.root))
        self.tree.addTopLevelItem(item)
        self.populate(item)
        self.tree.itemExpanded.connect(self.populate)
        self.tree.setCurrentItem(item)
        item.setExpanded(True)
        row = QHBoxLayout()
        row.addStretch()
        for label, action in (("Cancel", self.reject), ("Move here", self.accept)):
            b = QPushButton(label); b.clicked.connect(action); row.addWidget(b)
        layout.addLayout(row)

    def populate(self, item):
        if item.data(0, Qt.ItemDataRole.UserRole + 1): return
        item.takeChildren()
        try:
            path = files.inside(self.root, item.data(0, Qt.ItemDataRole.UserRole))
            for p in sorted(path.iterdir(), key=lambda x: x.name.casefold()):
                if p.name == ".blockconsole" or not p.is_dir() or p.is_symlink(): continue
                try: files.inside(self.root, p)
                except ValueError: continue
                child = QTreeWidgetItem([p.name])
                child.setData(0, Qt.ItemDataRole.UserRole, str(p))
                item.addChild(child)
                child.addChild(QTreeWidgetItem(["…"]))
        except OSError: pass
        item.setData(0, Qt.ItemDataRole.UserRole + 1, True)

    def destination(self):
        item = self.tree.currentItem()
        return Path(item.data(0, Qt.ItemDataRole.UserRole)) if item else self.root
