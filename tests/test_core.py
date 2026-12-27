import queue
import sys
import tempfile
import unittest
from pathlib import Path

from blockconsole.profiles import Profile, Store
from blockconsole.processes import ServerProcess


class ProfileTests(unittest.TestCase):
    def test_import_and_store(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "server.jar").touch()
            profile = Profile.create(temp)
            self.assertEqual(profile.command(), ["java", "-Xms2G", "-Xmx4G", "-jar", "server.jar", "nogui"])
            store = Store(root / "settings" / "profiles.json")
            store.save([profile])
            self.assertEqual(store.load(), [profile])

    def test_invalid_memory_and_jar(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "server.jar").touch()
            profile = Profile.create(temp)
            profile.max_gb = 1
            with self.assertRaises(ValueError):
                profile.validate()
            profile.max_gb = 4
            profile.jar = "../server.jar"
            with self.assertRaises(ValueError):
                profile.validate()

    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                Profile.create(temp)


class ProcessTests(unittest.TestCase):
    def test_console_and_graceful_stop(self):
        events = queue.Queue()
        server = ServerProcess("test", events)
        script = (
            "import sys\n"
            "print('ready', flush=True)\n"
            "for line in sys.stdin:\n"
            "    print('echo:' + line.strip(), flush=True)\n"
            "    if line.strip() == 'stop': break\n"
        )
        with tempfile.TemporaryDirectory() as temp:
            server.start([sys.executable, "-u", "-c", script], temp)
            try:
                self.assertEqual(events.get(timeout=5), ("test", "line", "ready\n"))
                server.send("list")
                self.assertEqual(events.get(timeout=5), ("test", "line", "echo:list\n"))
                server.stop()
                self.assertEqual(events.get(timeout=5), ("test", "line", "echo:stop\n"))
                self.assertEqual(events.get(timeout=5), ("test", "exit", 0))
            finally:
                if server.running:
                    server.terminate()
                server.process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()

