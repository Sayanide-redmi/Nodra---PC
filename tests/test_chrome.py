import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from PySide6.QtCore import Qt, QRectF, QPoint, QPointF
from PySide6.QtWidgets import QApplication
from blockconsole.chrome import rounded_path, GLOW_MARGIN


class ChromeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_rounded_path_clips_corners(self):
        path = rounded_path(QRectF(0, 0, 100, 80), 19)
        self.assertFalse(path.contains(QPointF(0, 0)))
        self.assertTrue(path.contains(QPointF(50, 40)))

    def test_glow_margin_allows_resize(self):
        from blockconsole.chrome import ChromeShell
        from PySide6.QtWidgets import QWidget
        owner = QWidget()
        shell = ChromeShell(owner, QWidget())
        shell.resize(500, 400)
        self.assertTrue(shell.edges_at(QPoint(1, 1)) & Qt.Edge.LeftEdge)
        self.assertGreater(GLOW_MARGIN, 0)
        owner.deleteLater()
