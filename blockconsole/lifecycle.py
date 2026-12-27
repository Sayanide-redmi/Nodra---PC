"""Keep the workspace available through the Windows notification area."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import psutil
from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QSystemTrayIcon, QMenu
from .branding import APP_NAME, app_icon
from .inline_dialogs import Prompt, exec_inline, MessageBox


def wait_for_restart_parent():
    """Wait for the old single-instance process before claiming its endpoint."""
    prefix = "--nodra-restart-after="
    argument = next((value for value in sys.argv if value.startswith(prefix)), None)
    if argument is None:
        return
    try:
        parent_pid = int(argument[len(prefix):])
    except ValueError as exc:
        raise RuntimeError("Invalid Nodra restart process identifier.") from exc

    try:
        psutil.Process(parent_pid).wait(timeout=30)
    except psutil.NoSuchProcess:
        pass
    except psutil.TimeoutExpired as exc:
        raise RuntimeError("The previous Nodra process did not exit in time.") from exc
    sys.argv.remove(argument)


class Instance(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        identity = hashlib.sha256(str(Path.home()).casefold().encode()).hexdigest()[:20]
        self.name = "NodraWorkspace-" + identity
        self.server = QLocalServer(self)
        self.activate = lambda: None
        self.server.newConnection.connect(self.on_connection)

    def claim(self):
        socket = QLocalSocket(self)
        socket.connectToServer(self.name)
        if socket.waitForConnected(500):
            socket.disconnectFromServer()
            socket.deleteLater()
            return False
        socket.deleteLater()
        if self.server.listen(self.name):
            return True
        # Remove a stale endpoint only after a connection attempt failed.
        QLocalServer.removeServer(self.name)
        if self.server.listen(self.name):
            return True
        raise RuntimeError("Could not start the Nodra workspace endpoint.")

    def on_connection(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.disconnected.connect(socket.deleteLater)
            socket.disconnectFromServer()
            self.activate()


class Lifecycle(QObject):
    def __init__(self, app, window, instance):
        super().__init__(app)
        self.app, self.window = app, window
        self.exiting = False
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        self.menu = QMenu()
        self.menu.addAction("Open Nodra", self.show)
        self.menu.addSeparator()
        self.menu.addAction("Exit Nodra", self.exit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_activated)
        self.available = QSystemTrayIcon.isSystemTrayAvailable()
        if self.available: self.tray.show()
        instance.activate = self.show
        app.aboutToQuit.connect(instance.server.close)
        app.aboutToQuit.connect(self.tray.hide)

    def show(self):
        if self.window.isMinimized():
            self.window.showNormal()
        else:
            self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show()

    def save_editors(self):
        from .file_browser import Editor
        for editor in self.window.findChildren(Editor):
            if editor.isVisible() and editor.editor.document().isModified():
                if not editor.save_current(): return False
                editor.accept()
        return True

    def request_close(self):
        dialog = Prompt(self.window, "Close Nodra window?",
            "Unsaved file edits will be saved. Servers and background operations will continue.")
        choice = [False]
        def confirm():
            choice[0] = True
            dialog.accept()
        dialog.buttons([("Cancel", dialog.reject), ("Close window", confirm)])
        exec_inline(dialog)
        if not choice[0] or not self.save_editors(): return
        if self.available:
            self.window.hide()
            self.tray.showMessage(APP_NAME, "Nodra is still running in the background.")
        else:
            self.window.showMinimized()

    def exit(self):
        if self.window.active or self.window.maintenance or self.window.files.busy or self.window.browser.busy:
            self.show()
            MessageBox.information(self.window, "Work in progress",
                "Stop servers and wait for current operations before exiting Nodra.")
            return
        self.show()
        if not self.save_editors(): return
        if MessageBox.question(self.window, "Exit Nodra", "Exit Nodra completely?") != MessageBox.StandardButton.Yes:
            return
        self.exiting = True
        if self.window.close():
            self.app.quit()
        else:
            self.exiting = False

    def restart(self):
        if self.window.active or self.window.maintenance or self.window.files.busy or self.window.browser.busy:
            self.show()
            MessageBox.information(self.window, "Work in progress",
                "Stop servers and wait for current operations before restarting Nodra.")
            return
        if MessageBox.question(self.window, "Restart Nodra",
                "Save open edits and restart Nodra to reload its program code?") != MessageBox.StandardButton.Yes:
            return
        if not self.save_editors():
            return

        self.exiting = True
        if not self.window.close():
            self.exiting = False
            self.show()
            return
        try:
            command = self._restart_command()
            subprocess.Popen(command, cwd=str(Path.cwd()), close_fds=True)
        except (OSError, ValueError) as exc:
            self.exiting = False
            self.show()
            MessageBox.warning(self.window, "Restart failed", str(exc))
            return
        self.app.quit()

    @staticmethod
    def _restart_command():
        wait_arg = f"--nodra-restart-after={os.getpid()}"
        if getattr(sys, "frozen", False):
            return [sys.executable, *sys.argv[1:], wait_arg]
        executable = Path(sys.executable)
        if executable.name.casefold() == "python.exe":
            gui_python = executable.with_name("pythonw.exe")
            if gui_python.is_file():
                executable = gui_python
        return [str(executable), *sys.argv, wait_arg]
