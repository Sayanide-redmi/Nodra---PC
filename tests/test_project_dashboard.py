"""Project rendering and navigation regressions."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
from pathlib import Path
import unittest
from PySide6.QtWidgets import QApplication
from blockconsole.providers import parse_gallery, GalleryImage, Details
from blockconsole.richtext import render_description, https_url
from blockconsole.profiles import Profile, Store
from blockconsole.ui import Window


class ProjectAndNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def test_markdown_images_tables_and_html(self):
        result = render_description("# Heading\n\n**Bold** and ![badge](https://example.org/badge.png)\n\n| A | B |\n| - | - |\n| 1 | 2 |", base="https://example.org/")
        for token in ("<h1>", "<strong>", "<img", "<table>"):
            self.assertIn(token, result)
        result = render_description('<script>bad()</script><img src="file:///tmp/a"><a href="javascript:bad()">x</a>', True, "https://example.org")
        self.assertNotIn("bad()", result)
        self.assertNotIn("file:", result)
        self.assertEqual(https_url("", "https://example.org"), "")

    def test_gallery_metadata(self):
        entries = parse_gallery([{"url":"https://example.org/a.png","title":"World","created":"2026-01-01"}, {"url":"file:///a"}])
        self.assertEqual(entries, (GalleryImage("https://example.org/a.png","World","","2026-01-01"),))

    def test_server_selection_and_manage_navigation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"one").mkdir()
            (root/"two").mkdir()
            store = Store(root/"profiles.json")
            store.save([Profile("1","One",str(root/"one"),loader="Fabric"),
                        Profile("2","Two",str(root/"two"),loader="Paper")])
            window = Window(store)
            window.tabs.go("Servers")
            window.select_id("2")
            self.assertEqual(window.current().id, "2")
            window.manage_server("2")
            self.assertEqual(window.tabs.currentIndex(), window.tabs.index_of("Console"))
            window.tabs.go("Dashboard")
            self.assertIn("Two", window.dashboard.status.text())
            self.assertEqual(window.dashboard.cards["Platform"].value.text(), "Paper")
            window.close()
            window.deleteLater()
            self.app.processEvents()
