"""Local SQLite workspace for mods that store data in server folders."""
from pathlib import Path
from contextlib import closing
from datetime import datetime
import os
import sqlite3
from uuid import uuid4
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QTableWidget,
    QTableWidgetItem, QInputDialog, QMessageBox, QFileDialog)
from .browser import button
from .files import inside, managed
from .storage import safe_name, state_dir
from .widgets import icon


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def discover(root):
    found = []
    for directory, dirs, names in os.walk(root, followlinks=False):
        path = Path(directory)
        depth = len(path.relative_to(root).parts)
        dirs[:] = [d for d in dirs if d != ".blockconsole" and not (path/d).is_symlink()
                   and not (hasattr(path/d, "is_junction") and (path/d).is_junction())] if depth < 5 else []
        for name in names:
            if Path(name).suffix.lower() in (".db", ".sqlite", ".sqlite3"):
                try: found.append(inside(root, path / name))
                except (OSError, ValueError): pass
        if len(found) >= 500: break
    return sorted(found)


def backup(root, path):
    folder = state_dir(root) / "database-backups"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (path.stem + "-" + uuid4().hex + ".sqlite")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
        with closing(sqlite3.connect(dest)) as target: source.backup(target)
    return dest


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class DatabasePage(QWidget):
    def __init__(self, running):
        super().__init__()
        self.running, self.root, self.path = running, None, None
        self.columns, self.original, self.ids = [], [], []
        self.rowid_name = None
        self.loading, self.editable = False, False
        col = QVBoxLayout(self)
        col.addWidget(QLabel("Databases", objectName="title"))
        col.addWidget(QLabel("Browse SQLite databases used by local mods.", objectName="muted"))
        row = QHBoxLayout()
        self.database = QComboBox()
        self.database.currentIndexChanged.connect(self.choose)
        row.addWidget(self.database, 1)
        row.addWidget(button("Refresh", self.refresh))
        row.addWidget(button("Open file", self.open_file))
        row.addWidget(button("New database", self.new_database))
        row.addWidget(button("MySQL / MariaDB", self.mysql))
        col.addLayout(row)
        row = QHBoxLayout()
        self.table = QComboBox()
        self.table.currentTextChanged.connect(self.load_table)
        row.addWidget(QLabel("Table"))
        row.addWidget(self.table, 1)
        row.addWidget(button("New table", self.new_table))
        row.addWidget(button("Add row", self.add_row))
        row.addWidget(button("Delete row", self.delete_row))
        col.addLayout(row)
        self.grid = QTableWidget()
        self.grid.itemChanged.connect(self.changed)
        col.addWidget(self.grid, 1)
        self.status = QLabel("", objectName="muted")
        self.status.setWordWrap(True)
        col.addWidget(self.status)
        actions = QHBoxLayout()
        actions.addStretch()
        self.save_button = button("Save changes", self.save, True)
        actions.addWidget(self.save_button)
        col.addLayout(actions)

    def load(self, profile):
        root = Path(profile.folder).resolve() if profile else None
        if root != self.root:
            self.root, self.path = root, None
            self.refresh()

    def writable(self):
        if not self.root or self.running(str(self.root)):
            self.status.setText("Stop the selected server before changing database data.")
            return False
        return True

    def refresh(self):
        self.database.blockSignals(True)
        self.database.clear()
        try:
            for p in discover(self.root) if self.root else []:
                self.database.addItem(str(p.relative_to(self.root)), str(p))
        except OSError as exc: self.status.setText(str(exc))
        self.database.blockSignals(False)
        self.choose(self.database.currentIndex())
        if self.database.count() == 0: self.status.setText("No SQLite files found in the server folder.")

    def choose(self, index):
        self.path = Path(self.database.itemData(index)) if index >= 0 else None
        self.table.blockSignals(True)
        self.table.clear()
        try:
            if self.path:
                with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro", uri=True)) as db:
                    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
                        self.table.addItem(name)
        except (OSError, sqlite3.Error) as exc: self.status.setText(str(exc))
        self.table.blockSignals(False)
        self.load_table(self.table.currentText())

    def load_table(self, name):
        self.loading = True
        self.grid.clear()
        self.grid.setRowCount(0)
        self.columns, self.original, self.ids = [], [], []
        self.editable = False
        try:
            if self.path and name:
                with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro", uri=True)) as db:
                    self.columns = [r[1] for r in db.execute("PRAGMA table_info("+quote(name)+")")]
                    try:
                        self.rowid_name = next((n for n in ("_rowid_", "rowid", "oid")
                                                 if n not in {c.lower() for c in self.columns}), None)
                        if not self.rowid_name: raise sqlite3.OperationalError("No available row ID")
                        rows = db.execute("SELECT "+self.rowid_name+", * FROM "+quote(name)+" LIMIT 500").fetchall()
                        self.editable = not self.running(str(self.root))
                    except sqlite3.OperationalError:
                        rows = [(None, *r) for r in db.execute("SELECT * FROM "+quote(name)+" LIMIT 500")]
                    self.grid.setColumnCount(len(self.columns))
                    self.grid.setHorizontalHeaderLabels(self.columns)
                    self.grid.setRowCount(len(rows))
                    for i, row in enumerate(rows):
                        self.ids.append(row[0])
                        self.original.append(tuple(row[1:]))
                        for j, value in enumerate(row[1:]):
                            item = QTableWidgetItem("NULL" if value is None else ("[binary]" if isinstance(value, bytes) else str(value)))
                            if not self.editable or isinstance(value, bytes):
                                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                            self.grid.setItem(i, j, item)
                    self.grid.resizeColumnsToContents()
                    self.status.setText(f"{len(rows)} rows shown (maximum 500). " + ("Editable." if self.editable else "Read-only."))
            else: self.status.setText("Select a database and table.")
        except sqlite3.Error as exc: self.status.setText(str(exc))
        finally: self.loading = False

    def changed(self, item):
        if not self.loading: self.status.setText("Unsaved changes. Save before switching tables.")

    def open_file(self):
        if not self.root: return
        name, _ = QFileDialog.getOpenFileName(self, "Open SQLite database", str(self.root), "SQLite (*.db *.sqlite *.sqlite3)")
        if not name: return
        try:
            path = inside(self.root, name)
            index = self.database.findData(str(path))
            if index < 0: self.database.addItem(str(path.relative_to(self.root)), str(path)); index = self.database.count()-1
            self.database.setCurrentIndex(index)
        except (OSError, ValueError) as exc: self.status.setText(str(exc))

    def mysql(self):
        from .mysql_browser import MysqlBrowser
        exec_inline(MysqlBrowser(self.root, self.running, self))

    def new_database(self):
        if not self.writable(): return
        name, ok = QInputDialog.getText(self, "New database", "Filename", text="mod-data.sqlite")
        if not ok: return
        try:
            if Path(name.strip()).suffix.lower() not in (".db", ".sqlite", ".sqlite3"):
                self.status.setText("Use a .db, .sqlite or .sqlite3 filename.")
                return
            path = managed(self.root, self.root / safe_name(name.strip()))
            with path.open("xb"): pass
            with closing(sqlite3.connect(path)) as db: db.execute("PRAGMA user_version=1")
            self.refresh()
            from .notifications import notify
            notify(self.window(), "Database created", path.name)
        except (OSError, ValueError, sqlite3.Error) as exc: self.status.setText(str(exc))

    def operation(self, fn, title="Database updated"):
        if not self.path or not self.writable(): return
        try:
            backup(self.root, self.path)
            with closing(sqlite3.connect(self.path)) as db:
                with db: fn(db)
            self.refresh()
            from .notifications import notify
            notify(self.window(), title, self.path.name)
        except (OSError, ValueError, sqlite3.Error) as exc: self.status.setText(str(exc))

    def new_table(self):
        if not self.path or not self.writable(): return
        name, ok = QInputDialog.getText(self, "New table", "Table name")
        if not ok or not name.strip(): return
        fields, ok = QInputDialog.getText(self, "New table", "Column names, separated by commas", text="name, value")
        if not ok: return
        cols = [x.strip() for x in fields.split(",") if x.strip()]
        if not cols: return
        self.operation(lambda db: db.execute("CREATE TABLE "+quote(name.strip())+
            " (id INTEGER PRIMARY KEY, "+", ".join(quote(c)+" TEXT" for c in cols)+")"))

    def add_row(self):
        if not self.table.currentText() or not self.editable: return
        name, cols = self.table.currentText(), self.columns[:]
        values = []
        for c in cols:
            value, ok = QInputDialog.getText(self, "Add row", c+" (blank = NULL)")
            if not ok: return
            values.append(value if value else None)
        self.operation(lambda db: db.execute("INSERT INTO "+quote(name)+" ("+", ".join(map(quote, cols))+
            ") VALUES ("+", ".join("?" for _ in cols)+")", values))

    def delete_row(self):
        i = self.grid.currentRow()
        if not self.editable or i < 0: return
        if QMessageBox.question(self, "Delete row", "Delete the selected row? A backup will be created.") != QMessageBox.StandardButton.Yes: return
        name, ident, old, cols = self.table.currentText(), self.ids[i], self.original[i], self.columns[:]
        def remove(db):
            sql = "DELETE FROM "+quote(name)+" WHERE "+self.rowid_name+"=? AND "
            sql += " AND ".join(quote(c)+" IS ?" for c in cols)
            if db.execute(sql, (ident, *old)).rowcount != 1:
                raise ValueError("A row changed on disk. Refresh and retry.")
        self.operation(remove)

    def save(self):
        if not self.editable or not self.writable(): return
        changes = []
        for i, original in enumerate(self.original):
            values = []
            for j, old in enumerate(original):
                text = self.grid.item(i,j).text()
                if isinstance(old, bytes): values.append(old); continue
                if text == ("NULL" if old is None else str(old)): values.append(old); continue
                if text == "NULL": values.append(None)
                elif isinstance(old, (int, float)):
                    try: values.append(type(old)(text))
                    except ValueError:
                        self.status.setText("Invalid numeric value for " + self.columns[j])
                        return
                else: values.append(text)
            if tuple(values) != original: changes.append((self.ids[i], original, values))
        if not changes: return
        name, cols = self.table.currentText(), self.columns[:]
        def update(db):
            for ident, old, values in changes:
                sql = "UPDATE "+quote(name)+" SET "+", ".join(quote(c)+"=?" for c in cols)
                sql += " WHERE "+self.rowid_name+"=? AND "+" AND ".join(quote(c)+" IS ?" for c in cols)
                if db.execute(sql, [*values, ident, *old]).rowcount != 1:
                    raise ValueError("A row changed on disk. Refresh and try again.")
        try: self.operation(update)
        except ValueError as exc: self.status.setText(str(exc))

