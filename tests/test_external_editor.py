import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from blockconsole.external_editor import ExternalEditorDialog, launch_editor


class ExternalEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_can_cancel_without_launching(self):
        dialog = ExternalEditorDialog(Path("world.dat"))
        dialog.reject()
        self.assertIsNone(dialog.choice)

    def test_launch_passes_file_as_separate_argument(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "editor.exe"
            exe.touch()
            target = Path(folder) / "world data.dat"
            with patch("blockconsole.external_editor.subprocess.Popen") as launch:
                launch_editor(exe, target)
                launch.assert_called_once_with([str(exe), str(target)], shell=False)

    def test_invalid_editor_is_rejected(self):
        with self.assertRaises(ValueError):
            launch_editor("missing-editor.exe", "world.dat")
