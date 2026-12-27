import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from blockconsole.profiles import Profile, is_paper
from blockconsole.storage import list_mods, request_mod, apply_changes
from blockconsole.provision import download_paper
from blockconsole.advanced import Preferences, PRESETS


class Response(io.BytesIO):
    pass


class PaperTests(unittest.TestCase):
    def test_profile_detection_and_plugin_queue(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "plugins").mkdir()
            (root / "plugins" / "Example.jar").write_bytes(b"plugin")
            p = Profile("id", "Paper", str(root), loader="Paper")
            self.assertTrue(is_paper(p))
            request_mod(root, "Example.jar", False, False, "plugin")
            self.assertEqual(list_mods(root, "plugin"), [("Example.jar", True, False)])
            apply_changes(root)
            self.assertEqual(list_mods(root, "plugin"), [("Example.jar", False, False)])
            request_mod(root, "Example.jar", True, True, "plugin")
            self.assertEqual((root / "plugins" / "Example.jar").read_bytes(), b"plugin")

    def test_paper_download_selects_latest_stable(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("test.txt", "test")
        data = buf.getvalue()
        import hashlib
        artifact = {"url": "https://example.test/paper.jar", "checksums": {"sha256": hashlib.sha256(data).hexdigest()}}
        builds = [{"id": 2, "channel": "STABLE", "downloads": {"server:default": artifact}},
                  {"id": 3, "channel": "EXPERIMENTAL", "downloads": {}}]
        def response(request, timeout):
            return Response(data if request.full_url.endswith(".jar") else json.dumps(builds).encode())
        with TemporaryDirectory() as tmp, patch("blockconsole.provision.urlopen", side_effect=response):
            target = Path(tmp) / "server.jar"
            download_paper("1.21.11", target, "test@example.com")
            self.assertEqual(target.read_bytes(), data)

    def test_paper_requires_contact(self):
        with self.assertRaises(ValueError):
            download_paper("1.21.11", Path("unused.jar"), "")


class PreferenceTests(unittest.TestCase):
    def test_roundtrip(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ui.json"
            prefs = Preferences(path)
            prefs.save(PRESETS["Forest"])
            self.assertEqual(Preferences(path).colors, PRESETS["Forest"])


if __name__ == "__main__":
    unittest.main()

