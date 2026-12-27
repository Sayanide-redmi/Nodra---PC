import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QPushButton
from blockconsole.inline_dialogs import MessageBox
from blockconsole.lifecycle import Instance, Lifecycle
from blockconsole.profiles import Store
from blockconsole.ui import Window


class DialogExitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def choose(self, window, title):
        def click():
            buttons = [b for b in window.findChildren(QPushButton) if b.isVisible() and b.text() == title]
            if buttons: buttons[0].click()
        QTimer.singleShot(20, click)

    def test_confirmation_returns_selected_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            window = Window(Store(Path(tmp)/"profiles.json"))
            window.show()
            self.choose(window, "Yes")
            self.assertEqual(MessageBox.question(window, "Confirm", "Continue?"), MessageBox.StandardButton.Yes)
            self.choose(window, "No")
            self.assertEqual(MessageBox.question(window, "Confirm", "Continue?"), MessageBox.StandardButton.No)
            window.close()
            window.deleteLater()

    def test_tray_exit_closes_window_and_requests_quit(self):
        with tempfile.TemporaryDirectory() as tmp:
            window = Window(Store(Path(tmp)/"profiles.json"))
            instance = Instance()
            life = Lifecycle(self.app, window, instance)
            life.app = SimpleNamespace(quit=Mock())
            window.lifecycle = life
            window.show()
            self.choose(window, "Yes")
            life.exit()
            self.assertTrue(life.exiting)
            self.assertFalse(window.isVisible())
            life.app.quit.assert_called_once()
            life.tray.hide()
            window.deleteLater()
