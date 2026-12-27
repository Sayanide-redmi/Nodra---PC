import tempfile
import unittest
from pathlib import Path
from blockconsole.storage import (list_mods, request_mod, apply_changes, install_file, read_motd,
                                  write_motd, read_json, state_dir, write_json, apply_appearance)


class StorageTests(unittest.TestCase):
    def test_mod_deferred_and_restored(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "mods").mkdir()
            (root / "mods" / "example.jar").write_bytes(b"mod")
            request_mod(root, "example.jar", False, False)
            self.assertEqual(list_mods(root), [("example.jar", True, False)])
            apply_changes(root)
            self.assertEqual(list_mods(root), [("example.jar", False, False)])
            request_mod(root, "example.jar", True, True)
            self.assertEqual((root / "mods" / "example.jar").read_bytes(), b"mod")

    def test_staged_install(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            install_file(root, "mod", "new.jar", b"data", True)
            self.assertFalse((root / "mods" / "new.jar").exists())
            apply_changes(root)
            self.assertEqual((root / "mods" / "new.jar").read_bytes(), b"data")

    def test_unicode_motd_and_rotation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "server.properties").write_text("server-port=25565\nmotd=old\n", encoding="ascii")
            text = "§aHello 🌍\n§bWorld"
            write_motd(root, text)
            self.assertEqual(read_motd(root), text)
            self.assertIn("server-port=25565", (root / "server.properties").read_text("ascii"))
            write_json(state_dir(root) / "appearance.json", {"motds": [text, "Second"], "index": 0, "rotate": True})
            apply_appearance(root)
            self.assertEqual(read_json(state_dir(root) / "appearance.json", {})["index"], 1)
            apply_appearance(root)
            self.assertEqual(read_motd(root), "Second")

    def test_reject_path_traversal(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                install_file(folder, "mod", "../bad.jar", b"x", False)


if __name__ == "__main__":
    unittest.main()

