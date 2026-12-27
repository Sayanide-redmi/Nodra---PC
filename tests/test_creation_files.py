import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zipfile
from blockconsole import files
from blockconsole.provision import ServerSpec, provision, validate_name, latest_stable


class ProvisionTests(unittest.TestCase):
    def test_name_and_eula(self):
        for name in ("../x", "CON", "bad:name", "trailing.", ""):
            with self.assertRaises(ValueError): validate_name(name)
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                provision(ServerSpec(folder, "Demo", "", "Hi", "1.21.11", "Vanilla"))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_staged_fabric(self):
        with tempfile.TemporaryDirectory() as folder:
            spec = ServerSpec(folder, "Demo", "Description", "§aHello 🌍", "1.21.11", "Fabric", eula=True)
            def download(url, path, sha1=None): path.write_bytes(b"jar")
            def metadata(url):
                if url.endswith("/installer"): return [{"version": "1.0", "stable": True}]
                return [{"loader": {"version": "0.18", "stable": True}}]
            with patch("blockconsole.provision.game_metadata", return_value={
                "javaVersion": {"majorVersion": 21}, "downloads": {"server": {"url": "unused"}}}), \
                 patch("blockconsole.provision.java_major", return_value=21), \
                 patch("blockconsole.provision.get_json", side_effect=metadata), \
                 patch("blockconsole.provision.save_download", side_effect=download):
                profile = provision(spec)
            root = Path(profile.folder)
            self.assertEqual(profile.command()[-2:], ["fabric-server-launch.jar", "nogui"])
            self.assertEqual((root / "eula.txt").read_text().strip(), "eula=true")
            self.assertTrue((root / "server.jar").exists())
            self.assertIn("server-port=25565", (root / "server.properties").read_text())
            self.assertEqual(profile.description, "Description")

    def test_failure_removes_only_stage(self):
        with tempfile.TemporaryDirectory() as folder:
            keep = Path(folder) / "keep.txt"
            keep.write_text("keep")
            spec = ServerSpec(folder, "Demo", "", "Hi", "1.21.11", "Vanilla", eula=True)
            with patch("blockconsole.provision.game_metadata", return_value={
                "downloads": {"server": {"url": "unused"}}}), \
                 patch("blockconsole.provision.java_major", return_value=21), \
                 patch("blockconsole.provision.save_download", side_effect=OSError("download failed")):
                with self.assertRaises(OSError): provision(spec)
            self.assertEqual(list(Path(folder).iterdir()), [keep])

    def test_loader_without_stable_flags(self):
        self.assertEqual(latest_stable([{"version": "0.9"}, {"version": "0.10"}, {"version": "1.0-beta"}]), "0.10")

    def test_quilt_installer_output_is_flattened(self):
        with tempfile.TemporaryDirectory() as folder:
            spec = ServerSpec(folder, "Demo", "", "Hi", "1.21.11", "Quilt", eula=True)
            def download(url, path, sha1=None): path.write_bytes(b"installer")
            def install(java, jar, args, root, progress):
                (root / "server").mkdir()
                (root / "server" / "quilt-server-launch.jar").write_bytes(b"launcher")
            with patch("blockconsole.provision.game_metadata", return_value={
                "downloads": {"server": {"url": "unused"}}}), \
                 patch("blockconsole.provision.java_major", return_value=21), \
                 patch("blockconsole.provision.get_json", return_value=[{"loader": {"version": "0.30.2"}}]), \
                 patch("blockconsole.provision.installer_version", return_value="1.0"), \
                 patch("blockconsole.provision.save_download", side_effect=download), \
                 patch("blockconsole.provision.run_installer", side_effect=install):
                profile = provision(spec)
            self.assertTrue((Path(profile.folder) / "quilt-server-launch.jar").exists())
            self.assertFalse((Path(profile.folder) / "server").exists())


class FileTests(unittest.TestCase):
    def test_edit_backup_and_conflict(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            p = root / "config.json"
            p.write_bytes(b'{"a":1}\r\n')
            text, encoding, newline, original = files.read_text(root, p)
            files.save_text(root, p, '{"a":2}\n', encoding, newline, original)
            self.assertEqual(p.read_bytes(), b'{"a":2}\r\n')
            self.assertEqual(len(list((root / ".blockconsole" / "file-backups").iterdir())), 1)
            with self.assertRaises(RuntimeError):
                files.save_text(root, p, "{}", encoding, newline, original)
            _, encoding, newline, original = files.read_text(root, p)
            with self.assertRaises(ValueError):
                files.save_text(root, p, "{bad", encoding, newline, original)

    def test_trash_restore_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            d = files.create_folder(root, root, "maps")
            (d / "readme.txt").write_text("hello")
            files.archive(root, d, root / "maps.zip")
            with zipfile.ZipFile(root / "maps.zip") as z:
                self.assertIn("maps/readme.txt", z.namelist())
            files.trash(root, d)
            self.assertFalse(d.exists())
            ident, _ = files.trash_entries(root)[0]
            files.restore(root, ident)
            self.assertTrue((d / "readme.txt").exists())
            with self.assertRaises(ValueError): files.managed(root, "../outside")


if __name__ == "__main__": unittest.main()

