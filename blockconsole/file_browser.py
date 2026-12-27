"""Embedded server file browser."""
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, QThreadPool, Signal, Slot, QRect, QRectF, QSize, QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QHeaderView, QStyle, QCheckBox, QFileDialog, QMessageBox, QInputDialog, QDialog, QDialogButtonBox,
    QListWidget, QListWidgetItem, QLineEdit, QFrame, QSplitter, QTreeWidget, QTreeWidgetItem, QMenu)
from .browser import button, Job
from . import files
from .widgets import icon, InsetCheckBox, paint_inset_checkbox
from .interaction import HoverRows
from .theme import current_accent, theme_color
from PySide6.QtGui import QColor, QPainter, QFont
from .code_editor import CodeEditor
from .notifications import notify
from .file_batch import FolderPicker, move_many, trash_many, archive_many
from .elevated_file_ops import elevated_move_many
from .external_editor import ExternalEditorDialog, windows_open_with, launch_editor


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class CheckFileList(QListWidget):
    def mousePressEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        if item and event.button() == Qt.MouseButton.LeftButton and event.position().x() < 40:
            item.setCheckState(Qt.CheckState.Unchecked if item.checkState() == Qt.CheckState.Checked else Qt.CheckState.Checked)
            event.accept()
            return
        super().mousePressEvent(event)


def draw_check(painter, rect, checked):
    paint_inset_checkbox(painter, rect, checked)


class FileRows(HoverRows):
    """Paint visible rows only, even in directories containing thousands of files."""
    def paint(self, painter, option, index):
        painter.save()
        painter.setClipRect(option.rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if option.state & QStyle.StateFlag.State_Selected:
            color = current_accent()
            color.setAlpha(55)
            painter.fillRect(option.rect, color)
        if self.opacity and self.rect.intersects(QRectF(option.rect)):
            color = current_accent()
            color.setAlpha(round(45 * self.opacity))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(self.rect, 7, 7)
        r = option.rect
        state = index.data(Qt.ItemDataRole.CheckStateRole)
        checked = getattr(state, "value", state) == Qt.CheckState.Checked.value
        draw_check(painter, QRect(r.left()+12, r.center().y()-8, 16, 16), checked)
        pix = index.data(Qt.ItemDataRole.DecorationRole)
        if pix: pix.paint(painter, QRect(r.left()+44, r.center().y()-11, 22, 22))
        name = index.data(Qt.ItemDataRole.DisplayRole) or ""
        meta = index.data(Qt.ItemDataRole.UserRole + 1) or ""
        font = option.font
        painter.setFont(font)
        painter.setPen(QColor(theme_color("#eee8fa")))
        width = max(0, r.width()-108)
        painter.drawText(QRect(r.left()+78, r.top()+5, width, 22),
                         Qt.AlignmentFlag.AlignVCenter, painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, width))
        small = QFont(font)
        small.setPointSizeF(max(8, font.pointSizeF()-1))
        painter.setFont(small)
        painter.setPen(QColor(theme_color("#b2a9c9")))
        painter.drawText(QRect(r.left()+78, r.top()+27, width, 20), Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(meta, Qt.TextElideMode.ElideRight, width))
        if index.data(Qt.ItemDataRole.UserRole + 2):
            painter.drawText(QRect(r.right()-23, r.top(), 16, r.height()), Qt.AlignmentFlag.AlignCenter, "›")
        painter.restore()


class Editor(QDialog):
    def __init__(self, root, path, running, parent):
        super().__init__(parent)
        self.root, self.path, self.running = root, path, running
        self.text, self.encoding, self.newline, self.original = files.read_text(root, path)
        self.setWindowTitle("Edit " + path.name)
        self.resize(960, 600)
        layout = QVBoxLayout(self)
        self.breadcrumb = QLabel(str(path.relative_to(root)).replace("\\", " / "))
        self.breadcrumb.setObjectName("section")
        layout.addWidget(self.breadcrumb)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(150)
        self.tree.setMaximumWidth(300)
        self.tree.itemExpanded.connect(self.populate)
        self.tree.itemDoubleClicked.connect(self.open_tree_file)
        root_item = QTreeWidgetItem([root.name])
        root_item.setData(0, Qt.ItemDataRole.UserRole, str(root))
        root_item.setIcon(0, icon("folder"))
        self.tree.addTopLevelItem(root_item)
        self.populate(root_item)
        root_item.setExpanded(True)
        split.addWidget(self.tree)
        self.editor = CodeEditor()
        self.editor.setPlainText(self.text)
        self.editor.document().setModified(False)
        split.addWidget(self.editor)
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        controls.accepted.connect(self.save)
        controls.rejected.connect(self.reject)
        layout.addWidget(controls)

    def populate(self, item):
        if item.data(0, Qt.ItemDataRole.UserRole + 1): return
        item.takeChildren()
        path = Path(item.data(0, Qt.ItemDataRole.UserRole))
        try:
            children = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            for p in children:
                if p == self.root / ".blockconsole": continue
                try: files.inside(self.root, p)
                except (OSError, ValueError): continue
                if not p.is_dir() and p.suffix.lower() not in files.TEXT_EXT: continue
                child = QTreeWidgetItem([p.name])
                child.setData(0, Qt.ItemDataRole.UserRole, str(p))
                child.setIcon(0, icon("folder" if p.is_dir() else "file"))
                item.addChild(child)
                if p.is_dir(): child.addChild(QTreeWidgetItem(["…"]))
        except OSError:
            pass
        item.setData(0, Qt.ItemDataRole.UserRole + 1, True)

    def open_tree_file(self, item, column):
        path = Path(item.data(0, Qt.ItemDataRole.UserRole) or self.root)
        if path.is_dir() or path == self.path: return
        if self.editor.document().isModified():
            choice = QMessageBox.question(self, "Unsaved changes", "Save changes before opening another file?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
            if choice == QMessageBox.StandardButton.Cancel: return
            if choice == QMessageBox.StandardButton.Save and not self.save_current(): return
        try: text, encoding, newline, original = files.read_text(self.root, path)
        except (OSError, ValueError, UnicodeError) as exc:
            QMessageBox.warning(self, "Open failed", str(exc))
            return
        self.path, self.encoding, self.newline, self.original = path, encoding, newline, original
        self.setWindowTitle("Edit " + path.name)
        self.breadcrumb.setText(str(path.relative_to(self.root)).replace("\\", " / "))
        self.editor.setPlainText(text)
        self.editor.document().setModified(False)

    def save_current(self):
        if self.running(str(self.root)):
            QMessageBox.warning(self, "Server running", "Stop the server before editing files.")
            return False
        try:
            files.save_text(self.root, self.path, self.editor.toPlainText(), self.encoding, self.newline, self.original)
            self.original = self.path.read_bytes()
            self.editor.document().setModified(False)
        except (OSError, ValueError, RuntimeError, UnicodeError) as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return False
        notify(self.window().parentWidget().window() if self.parentWidget() else self.window(), "File saved", self.path.name)
        return True

    def save(self):
        if self.save_current(): self.accept()

    def reject(self):
        if self.editor.document().isModified():
            choice = QMessageBox.question(self, "Unsaved changes", "Save changes before closing?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
            if choice == QMessageBox.StandardButton.Cancel: return
            if choice == QMessageBox.StandardButton.Save and not self.save_current(): return
        super().reject()


class FileBrowser(QWidget):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, running):
        super().__init__()
        self.running = running
        self.root = None
        self.current = None
        self.busy = False
        self.external_busy = lambda: False
        self.job = None
        self.history = []
        self.history_index = -1
        self.completed.connect(self.done, Qt.ConnectionType.QueuedConnection)
        self.failed.connect(self.error, Qt.ConnectionType.QueuedConnection)
        self.setObjectName("solidPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Server files", objectName="title"))
        self.path_label = QLabel("Select a server")
        self.path_label.setObjectName("muted")
        self.path_label.setWordWrap(True)
        layout.addWidget(self.path_label)
        row = QHBoxLayout()
        for title, fn in (("Up", self.up), ("Refresh", self.refresh), ("New folder", self.new_folder),
                          ("New file", self.new_file), ("Upload", self.upload),
                          ("From URL", self.from_url), ("Trash", self.show_trash)):
            row.addWidget(button(title, fn))
        row.addStretch()
        layout.addLayout(row)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter files and folders…")
        self.filter.textChanged.connect(self.filter_rows)
        layout.addWidget(self.filter)
        selection = QHBoxLayout()
        self.select_all = InsetCheckBox("Select all")
        self.select_all.clicked.connect(self.check_all)
        selection.addWidget(self.select_all)
        selection.addStretch()
        self.checked_count = QLabel("", objectName="muted")
        selection.addWidget(self.checked_count)
        layout.addLayout(selection)
        self.batch_bar = QWidget()
        batch = QHBoxLayout(self.batch_bar)
        batch.setContentsMargins(0, 2, 0, 5)
        for title, action in (("Move", self.move_checked), ("Archive", self.archive_checked),
                              ("Delete", self.delete_checked), ("Clear", lambda: self.check_all(False))):
            batch.addWidget(button(title, action))
        batch.addStretch()
        self.batch_bar.hide()
        self.batch_anim = QPropertyAnimation(self.batch_bar, b"maximumHeight", self)
        self.batch_anim.setDuration(170)
        self.batch_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        layout.addWidget(self.batch_bar)
        self.table = CheckFileList()
        self.table.setProperty("wheelPixels", 60)
        self.table.setUniformItemSizes(True)
        self.table.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.table._hover_rows = FileRows(self.table)
        self.table.setItemDelegate(self.table._hover_rows)
        self.table.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.table.itemClicked.connect(self.open_clicked)
        self.table.itemChanged.connect(self.selection_changed)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        for title, fn in (("Open / edit", self.open_selected), ("Rename", self.rename),
                          ("Delete", self.delete), ("ZIP", self.zip_selected), ("Download", self.download)):
            actions.addWidget(button(title, fn))
        layout.addLayout(actions)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def load(self, profile):
        root = Path(profile.folder).resolve() if profile else None
        if root != self.root:
            self.root = root
            self.current = root
            self.history = [root] if root else []
            self.history_index = 0 if root else -1
        self.refresh()

    def refresh(self):
        self.table.clear()
        if not self.root: return
        try:
            self.current = files.inside(self.root, self.current)
            self.path_label.setText("/" + str(self.current.relative_to(self.root)).replace("\\", "/")
                                    if self.current != self.root else "/  ·  Server root")
            items = sorted(self.current.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            items = [p for p in items if not (p == self.root / ".blockconsole")]
            pending = set(files.pending_trash(self.root))
            for p in items:
                try:
                    files.inside(self.root, p)
                    stat = p.stat()
                except (OSError, ValueError): continue
                item = QListWidgetItem(p.name)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
                item.setData(Qt.ItemDataRole.UserRole, str(p))
                folder = p.is_dir()
                relative = str(p.relative_to(self.root)).replace("\\", "/")
                meta = ("Folder" if folder else self.size(stat.st_size)) + "  ·  " + datetime.fromtimestamp(stat.st_mtime).strftime("%b %d, %Y %H:%M")
                if relative in pending:
                    meta += "  ·  Pending deletion after server stops"
                item.setData(Qt.ItemDataRole.UserRole + 1, meta)
                item.setData(Qt.ItemDataRole.UserRole + 2, folder)
                item.setIcon(icon("folder" if folder else "file", "#b7a6dd"))
                item.setSizeHint(QSize(0, 54))
                self.table.addItem(item)
            self.filter_rows(self.filter.text())
            self.selection_changed()
            self.status.setText("Server running · Mod and plugin deletions will apply after stop." if self.running(str(self.root)) else "")
        except (OSError, ValueError) as exc: self.status.setText(str(exc))

    @staticmethod
    def size(n):
        for unit in ("B", "KB", "MB", "GB"):
            if n < 1024 or unit == "GB": return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
            n /= 1024

    def filter_rows(self, query):
        for i in range(self.table.count()):
            item = self.table.item(i)
            item.setHidden(query.casefold() not in Path(item.data(Qt.ItemDataRole.UserRole)).name.casefold())

    def checked_paths(self):
        return [Path(self.table.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.table.count())
                if self.table.item(i).checkState() == Qt.CheckState.Checked]

    def check_all(self, checked):
        self.table.blockSignals(True)
        for i in range(self.table.count()):
            item = self.table.item(i)
            if not item.isHidden():
                item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self.table.viewport().update()
        self.selection_changed()

    def selection_changed(self, *_):
        paths = self.checked_paths()
        count = len(paths)
        self.checked_count.setText(f"{count} selected" if count else "")
        self.select_all.blockSignals(True)
        visible = [self.table.item(i) for i in range(self.table.count()) if not self.table.item(i).isHidden()]
        self.select_all.setChecked(bool(visible) and all(i.checkState() == Qt.CheckState.Checked for i in visible))
        self.select_all.blockSignals(False)
        if bool(count) == self.batch_bar.isVisible(): return
        self.batch_anim.stop()
        if count:
            self.batch_bar.setMaximumHeight(0)
            self.batch_bar.show()
            self.batch_anim.setStartValue(0)
            self.batch_anim.setEndValue(self.batch_bar.sizeHint().height())
            self.batch_anim.start()
        else:
            self.batch_bar.hide()

    def move_checked(self):
        paths = self.checked_paths()
        if not paths or not self.writable(): return
        picker = FolderPicker(self.root, self)
        if not exec_inline(picker): return
        destination = picker.destination()
        try:
            move_many(self.root, paths, destination)
        except OSError as exc:
            if not (isinstance(exc, PermissionError) or getattr(exc, "winerror", None) == 5):
                QMessageBox.warning(self, "File operation failed", str(exc))
                return
            answer = QMessageBox.question(
                self, "Administrator approval needed",
                "Windows denied permission to move these files. Retry this move with administrator approval?\n\n"
                "Nodra will request permission for this move only. It will not change folder permissions.")
            if answer != QMessageBox.StandardButton.Yes:
                return
            try:
                elevated_move_many(self.root, paths, destination)
            except (OSError, RuntimeError, ValueError, TimeoutError) as elevated_error:
                QMessageBox.warning(self, "Move failed", str(elevated_error))
                return
        except (ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, "File operation failed", str(exc))
            return
        notify(self.window(), "Items moved", f"{len(paths)} items")
        self.refresh()

    def archive_checked(self):
        paths = self.checked_paths()
        if not paths or not self.writable(): return
        name, ok = QInputDialog.getText(self, "Create archive", "Archive filename", text="archive.zip")
        if not ok: return
        def action():
            from .storage import safe_name
            root = self.root
            target = files.managed(root, self.current / safe_name(name.strip()))
            self.task(lambda: archive_many(root, paths, target), "Archive created")
        self.attempt(action)

    def delete_checked(self):
        paths = self.checked_paths()
        if not paths or self.busy: return
        if self.external_busy():
            QMessageBox.information(self, "Operation in progress", "Wait for the content browser operation to finish.")
            return
        running = self.running(str(self.root))
        if running and not all(self.is_content_jar(path) for path in paths):
            QMessageBox.information(self, "Server running", "Only mod and plugin JAR deletions can be queued while the server is running.")
            return
        if QMessageBox.question(self, "Move to trash", f"Move {len(paths)} items to trash?") != QMessageBox.StandardButton.Yes: return
        try:
            if running:
                files.queue_trash(self.root, paths)
                notify(self.window(), "Removal pending", f"{len(paths)} item(s) will move to trash after the server stops.", "info")
            else:
                trash_many(self.root, paths)
                notify(self.window(), "Moved to trash", f"{len(paths)} items")
            self.refresh()
        except OSError as exc:
            if getattr(exc, "winerror", None) == 32 and all(self.is_content_jar(path) for path in paths):
                try:
                    files.queue_trash(self.root, paths)
                    notify(self.window(), "Removal pending", f"{len(paths)} item(s) will move to trash after the file lock is released.", "info")
                    self.refresh()
                    return
                except (OSError, ValueError, RuntimeError):
                    pass
            QMessageBox.warning(self, "File operation failed", str(exc))
        except (ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, "File operation failed", str(exc))

    def selected(self):
        item = self.table.currentItem()
        return Path(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def writable(self):
        if not self.root or self.busy: return False
        if self.external_busy():
            QMessageBox.information(self, "Operation in progress", "Wait for the content browser operation to finish.")
            return False
        if self.running(str(self.root)):
            QMessageBox.information(self, "Server running", "Stop the server before changing files.")
            return False
        return True

    def attempt(self, fn):
        try:
            fn()
            return True
        except (OSError, ValueError, RuntimeError, UnicodeError) as exc:
            QMessageBox.warning(self, "File operation failed", str(exc))
            return False

    def navigate(self, target, record=True):
        if not self.root:
            return
        target = files.inside(self.root, target)
        if not target.is_dir():
            return
        if record and (not self.history or self.history[self.history_index] != target):
            next_index = self.history_index + 1
            if next_index < len(self.history) and self.history[next_index] == target:
                self.history_index = next_index
            else:
                del self.history[next_index:]
                self.history.append(target)
                self.history_index = len(self.history) - 1
        self.current = target
        self.refresh()

    def back(self):
        if self.history_index > 0:
            self.history_index -= 1
            self.current = self.history[self.history_index]
            self.refresh()

    def forward(self):
        if self.history_index + 1 < len(self.history):
            self.history_index += 1
            self.current = self.history[self.history_index]
            self.refresh()

    def up(self):
        if self.root and self.current != self.root:
            self.navigate(self.current.parent)

    def open_row(self, row, col):
        self.open_selected()

    def open_clicked(self, item):
        from PySide6.QtWidgets import QApplication
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier: return
        self.open_selected()

    def context_menu(self, point):
        item = self.table.itemAt(point)
        if not item: return
        self.table.setCurrentItem(item)
        menu = QMenu(self)
        for title, action in (("Open / edit", self.open_selected), ("Rename", self.rename),
                              ("Move to trash", self.delete), ("Create ZIP", self.zip_selected),
                              ("Download", self.download)):
            menu.addAction(title, action)
        menu.exec(self.table.viewport().mapToGlobal(point))

    def open_selected(self):
        p = self.selected()
        if not p: return
        if p.is_dir():
            self.navigate(p)
            return
        if not self.writable(): return
        if p.suffix.lower() not in files.TEXT_EXT:
            self.open_external(p)
            return
        try:
            editor = Editor(self.root, p, self.running, self)
        except ValueError:
            # Oversized, binary, or unsupported text encoding.
            self.open_external(p)
            return
        except OSError as exc:
            QMessageBox.warning(self, "Open failed", str(exc))
            return
        if exec_inline(editor): self.refresh()
        editor.deleteLater()

    def open_external(self, path):
        dialog = ExternalEditorDialog(path, self)
        if not exec_inline(dialog): return
        try:
            path = files.managed(self.root, path)
            if not path.is_file(): raise FileNotFoundError("The file no longer exists.")
            if dialog.choice == "installed":
                if not windows_open_with(path, self): return
            elif dialog.choice == "executable":
                launch_editor(dialog.executable, path)
            else: return
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Could not open editor", str(exc))
            return
        notify(self.window(), "External editor opened", "Save changes in the selected app.", "info")

    def new_file(self):
        if not self.writable(): return
        name, ok = QInputDialog.getText(self, "New file", "File name")
        if not ok: return
        def create():
            from .storage import safe_name
            path = files.managed(self.root, self.current / safe_name(name.strip()))
            with path.open("xb"):
                pass
        if self.attempt(create): notify(self.window(), "File created", name.strip())
        self.refresh()

    def from_url(self):
        if not self.writable(): return
        from urllib.parse import urlparse, unquote
        from .providers import request
        from .storage import safe_name
        url, ok = QInputDialog.getText(self, "Download from URL", "HTTPS file URL")
        if not ok: return
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc:
            QMessageBox.warning(self, "Invalid URL", "Enter an HTTPS file URL.")
            return
        name, ok = QInputDialog.getText(self, "Download from URL", "Destination filename",
                                       text=unquote(parsed.path.rsplit("/", 1)[-1]))
        if not ok: return
        def action():
            target = files.managed(self.root, self.current / safe_name(name.strip()))
            if target.exists(): raise FileExistsError("A file with that name already exists.")
            def download():
                files.new_bytes(target, request(url, binary=True))
            self.task(download, "File downloaded")
        self.attempt(action)

    def new_folder(self):
        if not self.writable(): return
        name, ok = QInputDialog.getText(self, "New folder", "Folder name")
        if ok:
            if self.attempt(lambda: files.create_folder(self.root, self.current, name.strip())):
                notify(self.window(), "Folder created", name.strip())
            self.refresh()

    def rename(self):
        p = self.selected()
        if not p or not self.writable(): return
        name, ok = QInputDialog.getText(self, "Rename", "New name", text=p.name)
        if not ok: return
        def move():
            from .storage import safe_name
            target = files.managed(self.root, p.parent / safe_name(name.strip()))
            if target.exists(): raise FileExistsError("A file with that name already exists.")
            files.managed(self.root, p).rename(target)
        if self.attempt(move): notify(self.window(), "Renamed", p.name + " → " + name.strip())
        self.refresh()

    @staticmethod
    def is_content_jar(path):
        path = Path(path)
        return path.suffix.lower() == ".jar" and path.parent.name.lower() in {"mods", "plugins"}

    def delete(self):
        p = self.selected()
        if not p or self.busy: return
        running = self.running(str(self.root))
        if running and not self.is_content_jar(p):
            QMessageBox.information(self, "Server running", "Only mod and plugin JAR deletions can be queued while the server is running.")
            return
        if self.external_busy():
            QMessageBox.information(self, "Operation in progress", "Wait for the content browser operation to finish.")
            return
        if QMessageBox.question(self, "Move to trash", f"Move {p.name} to Nodra trash?") == QMessageBox.StandardButton.Yes:
            try:
                if running:
                    files.queue_trash(self.root, [p])
                    notify(self.window(), "Removal pending", f"{p.name} will move to trash after the server stops.", "info")
                else:
                    files.trash(self.root, p)
                    notify(self.window(), "Moved to trash", p.name)
            except OSError as exc:
                if getattr(exc, "winerror", None) == 32 and self.is_content_jar(p):
                    try:
                        files.queue_trash(self.root, [p])
                        notify(self.window(), "Removal pending", f"{p.name} will move to trash after the file lock is released.", "info")
                    except (OSError, ValueError, RuntimeError):
                        QMessageBox.warning(self, "File operation failed", str(exc))
                else:
                    QMessageBox.warning(self, "File operation failed", str(exc))
            except (ValueError, RuntimeError) as exc:
                QMessageBox.warning(self, "File operation failed", str(exc))
            self.refresh()

    def show_trash(self):
        if not self.writable(): return
        def action():
            entries = files.trash_entries(self.root)
            if not entries:
                QMessageBox.information(self, "Trash", "Trash is empty.")
                return
            labels = [path + "  ·  " + ident[:8] for ident, path in entries]
            choice, ok = QInputDialog.getItem(self, "Restore from trash", "Choose an entry", labels, 0, False)
            if ok:
                files.restore(self.root, entries[labels.index(choice)][0])
                notify(self.window(), "Restored from trash", choice.split("  ·  ")[0])
        self.attempt(action)
        self.refresh()

    def task(self, fn, title="File operation completed"):
        if self.busy: return
        self.busy = True
        self.task_title = title
        self.status.setText("Working…")
        self.job = Job(fn)
        self.job.signals.done.connect(self.completed.emit)
        self.job.signals.failed.connect(self.failed.emit)
        QThreadPool.globalInstance().start(self.job)

    @Slot(object)
    def done(self, value):
        self.busy = False
        self.job = None
        self.refresh()
        self.status.setText("Operation completed.")
        notify(self.window(), self.task_title)

    @Slot(str)
    def error(self, error):
        self.busy = False
        self.job = None
        self.refresh()
        QMessageBox.warning(self, "File operation failed", error)

    def upload(self):
        if not self.writable(): return
        source, _ = QFileDialog.getOpenFileName(self, "Choose a file to upload")
        if not source: return
        def action():
            target = files.managed(self.root, self.current / Path(source).name)
            if target.exists(): raise FileExistsError("A file with that name already exists.")
            self.task(lambda: files.copy_file(source, target), "File uploaded")
        self.attempt(action)

    def zip_selected(self):
        p = self.selected()
        if not p or not self.writable(): return
        name, ok = QInputDialog.getText(self, "Create ZIP", "Archive filename", text=p.name + ".zip")
        if not ok: return
        def action():
            from .storage import safe_name
            target = files.managed(self.root, self.current / safe_name(name.strip()))
            root = self.root
            self.task(lambda: files.archive(root, p, target), "Archive created")
        self.attempt(action)

    def download(self):
        p = self.selected()
        if not p or not p.is_file() or self.busy: return
        target, _ = QFileDialog.getSaveFileName(self, "Download file", p.name)
        if not target: return
        if Path(target).resolve().is_relative_to(self.root) and not self.writable(): return
        overwrite = Path(target).exists()
        self.task(lambda: files.copy_file(p, target, overwrite), "File copied")

