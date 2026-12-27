"""Choose an installed Windows editor for files the built-in editor cannot read."""
import os
from pathlib import Path
import subprocess
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFileDialog


def windows_open_with(path, owner):
    """Display the Windows installed-app picker and launch the chosen application."""
    if os.name != "nt": raise OSError("The Windows app picker is unavailable.")
    import ctypes
    from ctypes import wintypes

    class OpenAsInfo(ctypes.Structure):
        _fields_ = [("file", wintypes.LPCWSTR), ("class_name", wintypes.LPCWSTR),
                    ("flags", ctypes.c_uint)]

    function = ctypes.WinDLL("shell32", use_last_error=True).SHOpenWithDialog
    function.argtypes = [wintypes.HWND, ctypes.POINTER(OpenAsInfo)]
    function.restype = ctypes.c_long
    info = OpenAsInfo(str(path), None, 0x00000004)  # OAIF_EXEC
    result = function(wintypes.HWND(int(owner.winId())), ctypes.byref(info))
    return result >= 0


def launch_editor(executable, path):
    app = Path(executable)
    if not app.is_file() or app.suffix.lower() != ".exe":
        raise ValueError("Select an installed Windows application (.exe).")
    subprocess.Popen([str(app), str(path)], shell=False)


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class ExternalEditorDialog(QDialog):
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = Path(path)
        self.choice = None
        self.executable = None
        self.setWindowTitle("Choose an editor")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        heading = QLabel("Choose an external editor", objectName="title")
        layout.addWidget(heading)
        detail = QLabel("Nodra cannot edit this file internally. Select an installed application to open it.")
        detail.setWordWrap(True)
        layout.addWidget(detail)
        name = QLabel(self.path.name, objectName="section")
        name.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(name)
        installed = QPushButton("Choose installed app…")
        installed.setEnabled(os.name == "nt")
        installed.clicked.connect(self.choose_installed)
        layout.addWidget(installed)
        browse = QPushButton("Browse for editor executable…")
        browse.clicked.connect(self.browse)
        layout.addWidget(browse)
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        layout.addLayout(row)

    def choose_installed(self):
        self.choice = "installed"
        self.accept()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select editor application", "", "Applications (*.exe)")
        if path:
            self.choice, self.executable = "executable", path
            self.accept()
