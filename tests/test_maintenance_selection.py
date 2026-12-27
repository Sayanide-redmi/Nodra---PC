import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from blockconsole.profiles import Profile, Store
from blockconsole.maintenance import trash_server, restore_server, reset_server_folder
from blockconsole.file_batch import move_many, trash_many, archive_many
from blockconsole.inline_dialogs import Prompt, exec_inline, InlineLayer
from blockconsole import files
from blockconsole.ui import Window


class MaintenanceTests(unittest.TestCase):
    def test_server_trash_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "server"
            root.mkdir()
            (root / "world.dat").write_bytes(b"world")
            profile = Profile("id", "Test", str(root))
            entry = trash_server(profile, [profile])
            self.assertFalse(root.exists())
            self.assertEqual((entry / "server/world.dat").read_bytes(), b"world")
            self.assertEqual(restore_server(entry), profile)
            self.assertEqual((root / "world.dat").read_bytes(), b"world")

    def test_reset_stages_before_replacing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "server"
            root.mkdir()
            (root / "old").write_text("old")
            profile = Profile("id", "Test", str(root))
            def provision(spec, progress):
                staged = Path(tmp) / "fresh"
                staged.mkdir()
                (staged / "server.jar").write_bytes(b"new")
                return replace(profile, id="new", folder=str(staged))
            with patch("blockconsole.maintenance.provision", side_effect=provision):
                fresh, entry = reset_server_folder(profile, None, [profile])
            self.assertEqual(fresh.id, profile.id)
            self.assertEqual((root / "server.jar").read_bytes(), b"new")
            self.assertEqual((entry / "server/old").read_text(), "old")

    def test_batch_operations_and_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dest").mkdir()
            (root / "a.txt").write_text("a")
            (root / "b.txt").write_text("b")
            archive_many(root, [root/"a.txt", root/"b.txt"], root/"both.zip")
            with zipfile.ZipFile(root/"both.zip") as archive:
                self.assertEqual(set(archive.namelist()), {"a.txt", "b.txt"})
            move_many(root, [root/"a.txt", root/"b.txt"], root/"dest")
            (root/"a.txt").write_text("conflict")
            with self.assertRaises(FileExistsError):
                move_many(root, [root/"dest/a.txt"], root)
            trash_many(root, [root/"dest/a.txt", root/"dest/b.txt"])
            entries = files.trash_entries(root)
            self.assertEqual(len(entries), 2)
            for ident, _ in entries: files.restore(root, ident)
            self.assertEqual((root/"dest/a.txt").read_text(), "a")


class InlineSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def test_inline_dialog_and_file_checkbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            server = root/"server"
            server.mkdir()
            (server/"test.txt").write_text("hello")
            store = Store(root/"profiles.json")
            store.save([Profile("id", "Test", str(server))])
            window = Window(store)
            window.show()
            window.tabs.go("Files")
            QTest.qWait(100)
            item = window.files.table.item(0)
            rect = window.files.table.visualItemRect(item)
            QTest.mouseClick(window.files.table.viewport(), Qt.MouseButton.LeftButton,
                             pos=rect.topLeft() + __import__("PySide6.QtCore", fromlist=["QPoint"]).QPoint(20, 20))
            self.assertEqual(item.checkState(), Qt.CheckState.Checked)
            self.assertEqual(len(window.files.checked_paths()), 1)
            dialog = Prompt(window, "Test", "In-app dialog")
            observed = []
            def finish():
                observed.append(bool(window.findChild(InlineLayer)))
                dialog.accept()
            QTimer.singleShot(30, finish)
            self.assertTrue(exec_inline(dialog))
            self.assertEqual(observed, [True])
            window.close()
            window.deleteLater()
            self.app.processEvents()
