"""Regression checks for themed controls and bounded scrolling."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from PySide6.QtCore import Qt, QPoint, QPointF, QCoreApplication
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QListWidget, QScrollArea, QWidget, QVBoxLayout, QPushButton, QComboBox, QTextEdit
from PySide6.QtTest import QTest
from blockconsole.theme import apply_theme, theme_color, map_color, DEFAULT_ACCENT
from blockconsole.widgets import icon
from blockconsole.interaction import SmoothInteraction, WHEEL_PIXELS
from blockconsole.file_browser import FileBrowser, FileRows
from blockconsole.ui import Window


class UiSmoothnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        cls.filter = SmoothInteraction(cls.app)
        cls.app.installEventFilter(cls.filter)

    @classmethod
    def tearDownClass(cls):
        cls.app.removeEventFilter(cls.filter)

    def tearDown(self):
        apply_theme(DEFAULT_ACCENT)
        self.app.processEvents()

    def test_theme_refreshes_surfaces_and_existing_icons(self):
        apply_theme(DEFAULT_ACCENT)
        button = QPushButton()
        button.setIcon(icon("folder"))
        before = button.icon().cacheKey()
        apply_theme("#55bbee")
        self.assertNotEqual(theme_color("#211b30"), "#211b30")
        self.assertNotEqual(button.icon().cacheKey(), before)
        self.assertEqual(map_color("#78e5c5", "#55bbee"), "#78e5c5")
        button.close()

    def test_wheel_distance_matches_scroll_area_and_list(self):
        host = QWidget()
        layout = QVBoxLayout(host)
        items = QListWidget()
        items.addItems([str(i) for i in range(200)])
        layout.addWidget(items)
        area = QScrollArea()
        content = QWidget()
        content.setMinimumHeight(5000)
        area.setWidget(content)
        layout.addWidget(area)
        host.resize(400, 400)
        host.show()
        QTest.qWait(150)
        def wheel(view):
            vp = view.viewport()
            event = QWheelEvent(QPointF(10, 10), QPointF(vp.mapToGlobal(QPoint(10, 10))),
                QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
            QCoreApplication.sendEvent(vp, event)
            for _ in range(30):
                QTest.qWait(30)
                bar = view.verticalScrollBar()
                if bar.value() == WHEEL_PIXELS: break
            return view.verticalScrollBar().value()
        self.assertEqual(wheel(items), WHEEL_PIXELS)
        self.assertEqual(wheel(area), WHEEL_PIXELS)
        host.close()

    def test_console_batch_preserves_lines_and_bounds_document(self):
        widget = QTextEdit()
        widget.document().setMaximumBlockCount(100)
        formatter = SimpleNamespace(prefs=SimpleNamespace(colors={"text":"#eeeeee", "accent":"#aabbcc",
            "success":"#00ff00", "warning":"#ffff00", "error":"#ff0000"}))
        formatter.line_color = lambda line, raw: Window.line_color(formatter, line, raw)
        Window.insert_lines(formatter, widget, (f"line {i}\n" for i in range(300)), True)
        self.assertLessEqual(widget.document().blockCount(), 100)
        self.assertIn("line 299", widget.toPlainText())
        widget.close()

    def test_popup_list_uses_pixel_scrolling(self):
        combo = QComboBox()
        combo.addItems([str(i) for i in range(200)])
        combo.show()
        combo.showPopup()
        QTest.qWait(100)
        view = combo.view()
        self.assertEqual(view.verticalScrollMode(), view.ScrollMode.ScrollPerPixel)
        self.assertTrue(hasattr(view, "_hover_rows"))
        combo.hidePopup()
        combo.close()

    def test_file_rows_do_not_allocate_widgets_per_file(self):
        with tempfile.TemporaryDirectory() as folder:
            for i in range(300):
                (Path(folder) / f"file-{i}.txt").write_text("test", encoding="utf-8")
            browser = FileBrowser(lambda _: False)
            browser.load(SimpleNamespace(folder=folder))
            self.assertEqual(browser.table.count(), 300)
            self.assertIsInstance(browser.table.itemDelegate(), FileRows)
            self.assertIsNone(browser.table.itemWidget(browser.table.item(0)))
            browser.close()
