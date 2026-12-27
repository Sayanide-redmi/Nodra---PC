"""Session-only MySQL/MariaDB data browser."""
import json
from pathlib import Path
from uuid import uuid4
from PySide6.QtCore import Qt, Signal, QThreadPool
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QSpinBox,
    QLabel, QComboBox, QTableWidget, QTableWidgetItem, QMessageBox, QInputDialog)
from .browser import Job, button
from .storage import state_dir
from .widgets import ThemedSpinBox


def quote(name):
    return "\u0060" + name.replace("\u0060", "\u0060\u0060") + "\u0060"


def connect(settings, database=None):
    try: import pymysql
    except ImportError: raise RuntimeError("Install the PyMySQL dependency to use MySQL databases.")
    return pymysql.connect(host=settings[0], port=settings[1], user=settings[2], password=settings[3],
                           database=database, connect_timeout=5, read_timeout=15, write_timeout=15,
                           charset="utf8mb4", autocommit=False)


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class MysqlBrowser(QDialog):
    delivered = Signal(object)

    def __init__(self, root, running, parent):
        super().__init__(parent)
        self.root, self.running = root, running
        self.settings = None
        self.rows, self.columns, self.keys = [], [], []
        self.editable = False
        self.jobs = set()
        self.delivered.connect(self.deliver, Qt.ConnectionType.QueuedConnection)
        self.setWindowTitle("MySQL / MariaDB")
        self.resize(850, 600)
        col = QVBoxLayout(self)
        col.addWidget(QLabel("MySQL / MariaDB", objectName="title"))
        form = QFormLayout()
        self.host = QLineEdit("127.0.0.1")
        self.port = ThemedSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(3306)
        self.user, self.password = QLineEdit(), QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        for name, widget in (("Host", self.host), ("Port", self.port), ("User", self.user), ("Password", self.password)):
            form.addRow(name, widget)
        col.addLayout(form)
        col.addWidget(button("Connect", self.open_connection, True))
        row = QHBoxLayout()
        self.db = QComboBox()
        self.table = QComboBox()
        row.addWidget(QLabel("Database"))
        row.addWidget(self.db, 1)
        row.addWidget(button("New database", self.new_database))
        row.addWidget(QLabel("Table"))
        row.addWidget(self.table, 1)
        row.addWidget(button("Refresh", self.load_tables))
        col.addLayout(row)
        self.grid = QTableWidget()
        col.addWidget(self.grid, 1)
        self.status = QLabel("Connect to an existing database service.", objectName="muted")
        col.addWidget(self.status)
        actions = QHBoxLayout()
        actions.addWidget(button("Add row", self.add_row))
        actions.addWidget(button("Delete row", self.delete_row))
        actions.addStretch()
        actions.addWidget(button("Save row changes", self.save, True))
        col.addLayout(actions)
        self.db.currentTextChanged.connect(lambda _: self.load_tables())
        self.table.currentTextChanged.connect(self.load_rows)

    def run(self, fn, done, notice=None):
        job = Job(fn)
        self.jobs.add(job)
        def ok(value):
            self.jobs.discard(job)
            if notice:
                from .notifications import notify
                notify(self.window(), notice)
            done(value)
        def fail(error):
            self.jobs.discard(job)
            self.status.setText(error)
        job.signals.done.connect(lambda value: self.delivered.emit((ok, value)))
        job.signals.failed.connect(lambda error: self.delivered.emit((fail, error)))
        self.status.setText("Working…")
        QThreadPool.globalInstance().start(job)

    def deliver(self, pair):
        if self.isVisible(): pair[0](pair[1])

    def query(self, database, fn):
        settings = self.settings
        def task():
            db = connect(settings, database)
            try:
                with db.cursor() as cursor:
                    result = fn(cursor)
                db.commit()
                return result
            except Exception:
                db.rollback()
                raise
            finally: db.close()
        return task

    def open_connection(self):
        self.settings = (self.host.text().strip(), self.port.value(), self.user.text(), self.password.text())
        def fetch(c):
            c.execute("SHOW DATABASES")
            return [r[0] for r in c.fetchall()]
        self.run(self.query(None, fetch), self.set_databases)

    def set_databases(self, names):
        self.db.blockSignals(True)
        self.db.clear()
        self.db.addItems(names)
        self.db.blockSignals(False)
        self.status.setText(f"{len(names)} databases available.")
        self.load_tables()

    def load_tables(self):
        name = self.db.currentText()
        if not self.settings or not name: return
        def fetch(c):
            c.execute("SHOW FULL TABLES WHERE Table_type='BASE TABLE'")
            return [r[0] for r in c.fetchall()]
        def done(names):
            if name != self.db.currentText(): return
            self.table.blockSignals(True)
            self.table.clear()
            self.table.addItems(names)
            self.table.blockSignals(False)
            self.load_rows(self.table.currentText())
        self.run(self.query(name, fetch), done)

    def load_rows(self, table):
        database = self.db.currentText()
        self.grid.clear()
        self.grid.setRowCount(0)
        self.rows = []
        if not database or not table or not self.settings: return
        def fetch(c):
            c.execute("SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (table,))
            engine = c.fetchone()
            c.execute("SHOW KEYS FROM "+quote(table)+" WHERE Key_name='PRIMARY'")
            keys = [r[4] for r in c.fetchall()]
            c.execute("SELECT * FROM "+quote(table)+" LIMIT 500")
            return [d[0] for d in c.description], list(c.fetchall()), keys, bool(engine and engine[0] == "InnoDB")
        def done(result):
            if (database, table) != (self.db.currentText(), self.table.currentText()): return
            self.columns, self.rows, self.keys, transactional = result
            self.editable = bool(self.keys and transactional and self.root and not self.running(str(self.root)))
            self.grid.setColumnCount(len(self.columns))
            self.grid.setHorizontalHeaderLabels(self.columns)
            self.grid.setRowCount(len(self.rows))
            for i, row in enumerate(self.rows):
                for j, value in enumerate(row):
                    item = QTableWidgetItem("NULL" if value is None else "[binary]" if isinstance(value, bytes) else str(value))
                    if not self.editable or isinstance(value, bytes) or self.columns[j] in self.keys:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.grid.setItem(i, j, item)
            self.grid.resizeColumnsToContents()
            self.status.setText(f"{len(self.rows)} rows shown. " + ("Editable." if self.editable else "Read-only."))
        self.run(self.query(database, fetch), done)

    def new_database(self):
        if not self.settings: return
        name, ok = QInputDialog.getText(self, "New database", "Database name")
        if not ok or not name.strip(): return
        name = name.strip()
        if not name.replace("_", "").isalnum():
            self.status.setText("Use letters, numbers and underscores.")
            return
        if QMessageBox.question(self, "Create database", "Create "+name+" on the connected service?") != QMessageBox.StandardButton.Yes: return
        def create(c): c.execute("CREATE DATABASE "+quote(name))
        self.run(self.query(None, create), lambda _: self.open_connection(), "Database created")

    def save(self):
        if not self.editable or not self.root or self.running(str(self.root)): return
        changes = []
        for i, old in enumerate(self.rows):
            vals = list(old)
            for j, value in enumerate(old):
                if isinstance(value, bytes) or self.columns[j] in self.keys: continue
                text = self.grid.item(i, j).text()
                if text == ("NULL" if value is None else str(value)): continue
                try:
                    vals[j] = None if text == "NULL" else type(value)(text) if isinstance(value, (int, float)) else text
                except ValueError:
                    self.status.setText("Invalid value for "+self.columns[j])
                    return
            if tuple(vals) != old: changes.append((old, vals))
        if not changes: return
        database, table = self.db.currentText(), self.table.currentText()
        columns, keys = self.columns[:], self.keys[:]
        if not self.snapshot(database, table, columns, [old for old, _ in changes]): return
        def update(c):
            for old, vals in changes:
                sql = "UPDATE "+quote(table)+" SET "+", ".join(quote(k)+"=%s" for k in columns)
                sql += " WHERE "+" AND ".join(quote(k)+" <=> %s" for k in columns)
                c.execute(sql, [*vals, *old])
                if c.rowcount != 1: raise ValueError("A row changed on the database. Refresh and retry.")
        self.run(self.query(database, update), lambda _: self.load_rows(table), "Database changes saved")

    def snapshot(self, database, table, columns, rows):
        try:
            folder = state_dir(self.root) / "database-backups"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / ("mysql-rows-"+uuid4().hex+".json")).write_text(
                json.dumps({"database":database, "table":table, "columns":columns, "rows":rows},
                           default=str, indent=2), encoding="utf-8")
            return True
        except OSError as exc:
            self.status.setText(str(exc))
            return False

    def can_edit(self):
        return self.editable and self.root and not self.running(str(self.root))

    def add_row(self):
        if not self.can_edit(): return
        values = {}
        for column in self.columns:
            text, ok = QInputDialog.getText(self, "Add row", column+" (blank = database default)")
            if not ok: return
            if text: values[column] = text
        database, table = self.db.currentText(), self.table.currentText()
        def insert(c):
            if values:
                c.execute("INSERT INTO "+quote(table)+" ("+", ".join(map(quote, values))+
                          ") VALUES ("+", ".join("%s" for _ in values)+")", tuple(values.values()))
            else: c.execute("INSERT INTO "+quote(table)+" () VALUES ()")
        self.run(self.query(database, insert), lambda _: self.load_rows(table), "Row added")

    def delete_row(self):
        index = self.grid.currentRow()
        if not self.can_edit() or index < 0: return
        if QMessageBox.question(self, "Delete row", "Delete the selected row after saving a snapshot?") != QMessageBox.StandardButton.Yes: return
        database, table, old, columns = self.db.currentText(), self.table.currentText(), self.rows[index], self.columns[:]
        if not self.snapshot(database, table, columns, [old]): return
        def remove(c):
            sql = "DELETE FROM "+quote(table)+" WHERE "+" AND ".join(quote(k)+" <=> %s" for k in columns)
            c.execute(sql, old)
            if c.rowcount != 1: raise ValueError("A row changed on the database. Refresh and retry.")
        self.run(self.query(database, remove), lambda _: self.load_rows(table), "Row deleted")

