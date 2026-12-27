import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
import unittest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from blockconsole.dashboard import Metrics, installation_status
from blockconsole.profiles import Profile, Store
from blockconsole.ui import Window


class DashboardLiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def test_process_metrics_are_sampled(self):
        process = SimpleNamespace(running=True, process=SimpleNamespace(pid=os.getpid()),
                                  started_at=time.monotonic()-10)
        metrics = Metrics()
        self.assertIsNone(metrics.sample(process)[0])
        time.sleep(0.05)
        cpu, memory, uptime = metrics.sample(process)
        self.assertIsNotNone(cpu)
        self.assertGreater(memory, 0)
        self.assertGreaterEqual(uptime, 10)

    def test_installation_check_changes_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = Profile("id", "Test", tmp)
            self.assertIn("Missing", installation_status(profile)[1])
            (Path(tmp)/"server.jar").touch()
            self.assertEqual(installation_status(profile), ("Available", "Available"))

    def test_idle_dashboard_refreshes_and_pauses_when_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            server = root/"server"
            server.mkdir()
            store = Store(root/"profiles.json")
            store.save([Profile("id", "Test", str(server))])
            window = Window(store)
            window.show()
            QTest.qWait(80)
            window.dashboard.refresh_timer.setInterval(50)
            (server/"server.jar").touch()
            QTest.qWait(150)
            self.assertIn("Available", window.dashboard.launcher_check.text())
            window.tabs.go("Servers")
            QTest.qWait(80)
            self.assertFalse(window.dashboard.refresh_timer.isActive())
            window.close()
            window.deleteLater()
            self.app.processEvents()
