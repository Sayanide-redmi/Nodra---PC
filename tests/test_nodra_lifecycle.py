import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from uuid import uuid4
from PySide6.QtCore import Qt, QPoint, QPointF, QCoreApplication
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from blockconsole.branding import app_icon, APP_NAME
from blockconsole.lifecycle import Instance
from blockconsole.code_editor import CodeEditor
from blockconsole.interaction import SmoothInteraction


class NodraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def test_brand_icon(self):
        self.assertEqual(APP_NAME, "Nodra")
        self.assertFalse(app_icon().pixmap(32, 32).isNull())

    def test_second_instance_reuses_workspace(self):
        first, second = Instance(), Instance()
        first.name = second.name = "NodraTest-" + uuid4().hex
        activated = []
        first.activate = lambda: activated.append(True)
        try:
            self.assertTrue(first.claim())
            self.assertFalse(second.claim())
            QTest.qWait(50)
            self.assertEqual(activated, [True])
        finally:
            first.server.close()
            second.server.close()

    def test_editor_wheel_uses_line_units(self):
        smooth = SmoothInteraction(self.app)
        self.app.installEventFilter(smooth)
        editor = CodeEditor()
        editor.setPlainText("\n".join(str(i) for i in range(500)))
        editor.resize(500, 300)
        editor.show()
        try:
            QTest.qWait(50)
            viewport = editor.viewport()
            event = QWheelEvent(QPointF(10, 10), QPointF(viewport.mapToGlobal(QPoint(10, 10))),
                QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
            QCoreApplication.sendEvent(viewport, event)
            QTest.qWait(300)
            self.assertGreater(editor.verticalScrollBar().value(), 0)
            self.assertLessEqual(editor.verticalScrollBar().value(), 4)
        finally:
            editor.close()
            self.app.removeEventFilter(smooth)
